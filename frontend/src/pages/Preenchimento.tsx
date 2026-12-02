import { useEffect, useMemo, useState } from 'react';
import { useApp } from '../context/AppContext';
import { StatusBadge } from '../components/StatusBadge';
import { FluxoStatus } from '../components/FluxoStatus';
import { ErroApi } from '../services/api';
import type { RegistroIndicador } from '../types';

function mensagemDe(erro: unknown) {
  if (erro instanceof ErroApi) {
    return Object.values(erro.campos).flat().join(' ') || 'Não foi possível concluir a operação.';
  }
  return 'Não foi possível falar com o servidor.';
}

export function Preenchimento() {
  const { registros, competenciaId, competencias, salvarRascunho, enviarRegistros } = useApp();
  const [avaliadoId, setAvaliadoId] = useState('');
  const [marcados, setMarcados] = useState<string[]>([]);
  const [selecionado, setSelecionado] = useState<RegistroIndicador | null>(null);
  const [valor, setValor] = useState('');
  const [observacoes, setObservacoes] = useState('');
  const [mensagem, setMensagem] = useState<string | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const competencia = competencias.find((c) => c.id === competenciaId);
  const competenciaFechada = competencia?.status === 'Encerrado';

  const daCompetencia = useMemo(
    () => registros.filter((r) => r.competenciaId === competenciaId),
    [registros, competenciaId],
  );

  const avaliados = useMemo(() => {
    const mapa = new Map<string, string>();
    for (const registro of daCompetencia) {
      if (!registro.avaliadoId) continue;
      mapa.set(registro.avaliadoId, registro.avaliadoNome || registro.avaliadoId);
    }
    return [...mapa.entries()].map(([id, nome]) => ({ id, nome }));
  }, [daCompetencia]);

  const doAvaliado = daCompetencia.filter((r) => r.avaliadoId === avaliadoId);

  useEffect(() => {
    if (avaliados.length === 0) {
      setAvaliadoId('');
      return;
    }
    if (!avaliados.some((item) => item.id === avaliadoId)) {
      setAvaliadoId(avaliados[0].id);
    }
  }, [avaliados, avaliadoId]);

  function escolherAvaliado(id: string) {
    setAvaliadoId(id);
    setMarcados([]);
    setMensagem(null);
    setErro(null);
  }

  function podeEditar(registro: RegistroIndicador) {
    return !competenciaFechada && registro.status === 'Rascunho';
  }

  function abrirFormulario(registro: RegistroIndicador) {
    setSelecionado(registro);
    setValor(registro.valorInformado !== null ? String(registro.valorInformado) : '');
    setObservacoes(registro.observacoes ?? '');
    setMensagem(null);
    setErro(null);
  }

  function fechar() {
    setSelecionado(null);
  }

  function alternar(id: string) {
    setMarcados((atual) => (atual.includes(id) ? atual.filter((item) => item !== id) : [...atual, id]));
  }

  async function handleSalvarRascunho() {
    if (!selecionado || valor === '' || enviando) return;
    setEnviando(true);
    setErro(null);
    try {
      await salvarRascunho(selecionado.id, Number(valor), observacoes);
      setMensagem('Rascunho salvo.');
      setSelecionado(null);
    } catch (e) {
      setErro(mensagemDe(e));
    } finally {
      setEnviando(false);
    }
  }

  async function enviar(opcoes: { ids?: string[]; avaliado?: string }) {
    if (enviando || competenciaFechada) return;
    const [anoTexto, mesTexto] = competenciaId.split('-');
    const ano = Number(anoTexto);
    const mes = Number(mesTexto);
    if (!ano || !mes) return;
    setEnviando(true);
    setErro(null);
    setMensagem(null);
    try {
      const enviados = await enviarRegistros({ ano, mes, ...opcoes });
      setMarcados([]);
      setMensagem(
        enviados.length === 1 ? '1 indicador enviado.' : `${enviados.length} indicadores enviados.`,
      );
    } catch (e) {
      setErro(mensagemDe(e));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div className="page-header-titles">
          <div className="breadcrumb">Técnico</div>
          <h1>Preenchimento de indicadores — {competencia?.label}</h1>
        </div>
        <div className="page-header-actions">
          <button
            className="btn"
            type="button"
            disabled={marcados.length === 0 || competenciaFechada || enviando}
            onClick={() => void enviar({ ids: marcados })}
          >
            Enviar seleção
          </button>
          <button
            className="btn btn-primary"
            type="button"
            disabled={!avaliadoId || competenciaFechada || enviando}
            onClick={() => void enviar({ avaliado: avaliadoId })}
          >
            Enviar deste avaliado
          </button>
        </div>
      </div>

      {competenciaFechada && (
        <div className="section">
          <span className="tag-locked">Competência encerrada — lançamentos bloqueados</span>
        </div>
      )}

      {mensagem && (
        <div className="section">
          <p className="helper-text" style={{ color: 'var(--color-success)' }}>
            {mensagem}
          </p>
        </div>
      )}
      {erro && !selecionado && (
        <div className="section">
          <p className="helper-text" style={{ color: 'var(--color-danger)' }}>
            {erro}
          </p>
        </div>
      )}

      <div className="section">
        <div className="form-field" style={{ maxWidth: 360 }}>
          <label htmlFor="avaliado">Avaliado</label>
          <select id="avaliado" value={avaliadoId} onChange={(e) => escolherAvaliado(e.target.value)}>
            {avaliados.length === 0 && <option value="">Nenhum avaliado no escopo</option>}
            {avaliados.map((item) => (
              <option key={item.id} value={item.id}>
                {item.nome}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="section">
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th />
                <th>Indicador</th>
                <th className="cell-num">Meta</th>
                <th className="cell-num">Valor informado</th>
                <th>Status</th>
                <th>Ação</th>
              </tr>
            </thead>
            <tbody>
              {doAvaliado.map((r) => {
                const editavel = podeEditar(r);
                const podeMarcar = editavel && r.valorInformado !== null;
                return (
                  <tr key={r.id}>
                    <td>
                      <input
                        type="checkbox"
                        checked={marcados.includes(r.id)}
                        disabled={!podeMarcar}
                        onChange={() => alternar(r.id)}
                        aria-label={`Selecionar ${r.indicadorNome}`}
                      />
                    </td>
                    <td>
                      <div className="cell-strong">{r.indicadorNome}</div>
                      <div className="cell-muted">{r.indicadorCodigo}</div>
                    </td>
                    <td className="cell-num">{r.meta != null ? `${r.meta}%` : '—'}</td>
                    <td className="cell-num">{r.valorInformado !== null ? `${r.valorInformado}%` : '—'}</td>
                    <td>
                      <StatusBadge status={r.status} />
                    </td>
                    <td>
                      <button className="btn btn-sm" type="button" disabled={!editavel} onClick={() => abrirFormulario(r)}>
                        Preencher
                      </button>
                    </td>
                  </tr>
                );
              })}
              {doAvaliado.length === 0 && (
                <tr>
                  <td colSpan={6}>
                    <div className="empty-state">Não há indicador para lançar neste avaliado.</div>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selecionado && (
        <div className="modal-overlay" onClick={fechar}>
          <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div>
                <div className="helper-text">
                  {selecionado.indicadorCodigo}
                  {selecionado.avaliadoNome ? ` · ${selecionado.avaliadoNome}` : ''}
                </div>
                <h2>{selecionado.indicadorNome}</h2>
              </div>
              <button className="modal-close" type="button" onClick={fechar} aria-label="Fechar">
                ✕
              </button>
            </div>
            <div className="modal-body">
              <FluxoStatus atual={selecionado.status} />

              <div className="form-grid" style={{ marginTop: 18 }}>
                <div className="form-field">
                  <label>Avaliado</label>
                  <input value={selecionado.avaliadoNome || selecionado.avaliadoId || ''} disabled />
                </div>
                <div className="form-field">
                  <label>Competência</label>
                  <input value={competencia?.label ?? ''} disabled />
                </div>
                <div className="form-field">
                  <label>Meta</label>
                  <input value={selecionado.meta != null ? `${selecionado.meta}%` : '—'} disabled />
                </div>
                <div className="form-field span-2">
                  <label htmlFor="valor">Valor a informar</label>
                  <input
                    id="valor"
                    type="number"
                    min={0}
                    value={valor}
                    onChange={(e) => setValor(e.target.value)}
                  />
                </div>
                <div className="form-field span-2">
                  <label htmlFor="obs">Observações</label>
                  <textarea id="obs" value={observacoes} onChange={(e) => setObservacoes(e.target.value)} />
                </div>
              </div>

              {erro && (
                <p className="helper-text" style={{ marginTop: 14, color: 'var(--color-danger)' }}>
                  {erro}
                </p>
              )}
            </div>
            <div className="modal-footer">
              <button className="btn" type="button" onClick={fechar}>
                Cancelar
              </button>
              <button className="btn btn-primary" type="button" onClick={() => void handleSalvarRascunho()} disabled={valor === '' || enviando}>
                Salvar rascunho
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
