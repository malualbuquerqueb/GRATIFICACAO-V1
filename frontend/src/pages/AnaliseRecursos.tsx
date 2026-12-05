import { useEffect, useState } from 'react';
import { api, ErroApi } from '../services/api';
import type { CompetenciaPublicada, Recurso } from '../services/api';

const STATUS: Record<Recurso['status'], string> = {
  aberto: 'Aberto',
  deferido: 'Deferido',
  indeferido: 'Indeferido',
};

const SELO: Record<Recurso['status'], string> = {
  aberto: 'badge-enviado',
  deferido: 'badge-validado',
  indeferido: 'badge-devolvido',
};

function chave(item: CompetenciaPublicada) {
  return `${item.ano}-${item.mes}`;
}

function mensagem(erro: unknown, reserva: string) {
  if (erro instanceof ErroApi) {
    return Object.values(erro.campos).flat().join(' ') || reserva;
  }
  return reserva;
}

function exibir(valor: string | null) {
  if (valor == null || valor === '') return '—';
  const numero = Number(valor);
  if (Number.isNaN(numero)) return valor;
  return numero.toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 2 });
}

function quando(iso: string | null) {
  if (!iso) return '—';
  const data = new Date(iso);
  if (Number.isNaN(data.getTime())) return iso;
  return data.toLocaleString('pt-BR');
}

export function AnaliseRecursos() {
  const [competencias, setCompetencias] = useState<CompetenciaPublicada[]>([]);
  const [selecionada, setSelecionada] = useState('');
  const [status, setStatus] = useState('');
  const [recursos, setRecursos] = useState<Recurso[]>([]);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState('');
  const [julgando, setJulgando] = useState<Recurso | null>(null);
  const [decisao, setDecisao] = useState<'deferido' | 'indeferido' | ''>('');
  const [valor, setValor] = useState('');
  const [justificativa, setJustificativa] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [erroJulgamento, setErroJulgamento] = useState('');

  useEffect(() => {
    let ativo = true;
    api
      .listarCompetenciasPublicadas()
      .then((lista) => {
        if (!ativo) return;
        setCompetencias(lista);
        setSelecionada((atual) => atual || (lista[0] ? chave(lista[0]) : ''));
      })
      .catch((e: unknown) => {
        if (!ativo) return;
        setErro(mensagem(e, 'Não foi possível carregar as competências publicadas.'));
      });
    return () => {
      ativo = false;
    };
  }, []);

  useEffect(() => {
    if (!selecionada) {
      setRecursos([]);
      return;
    }
    const [ano, mes] = selecionada.split('-').map(Number);
    let ativo = true;
    setCarregando(true);
    setErro('');
    api
      .listarRecursos({ ano, mes, status: status || undefined })
      .then((lista) => {
        if (ativo) setRecursos(lista);
      })
      .catch((e: unknown) => {
        if (!ativo) return;
        setRecursos([]);
        setErro(mensagem(e, 'Não foi possível carregar os recursos.'));
      })
      .finally(() => {
        if (ativo) setCarregando(false);
      });
    return () => {
      ativo = false;
    };
  }, [selecionada, status]);

  function abrir(item: Recurso) {
    setJulgando(item);
    setDecisao('');
    setValor('');
    setJustificativa('');
    setErroJulgamento('');
  }

  async function confirmar() {
    if (!julgando || !selecionada || !decisao) return;
    if (!justificativa.trim()) {
      setErroJulgamento('Informe a justificativa do julgamento.');
      return;
    }
    if (decisao === 'deferido' && !valor.trim()) {
      setErroJulgamento('Informe o valor corrigido.');
      return;
    }
    const [ano, mes] = selecionada.split('-').map(Number);
    setEnviando(true);
    setErroJulgamento('');
    try {
      await api.julgarRecurso(julgando.id, {
        decisao,
        justificativa: justificativa.trim(),
        ...(decisao === 'deferido' ? { valor_corrigido: valor.trim() } : {}),
      });
      const lista = await api.listarRecursos({ ano, mes, status: status || undefined });
      setRecursos(lista);
      setJulgando(null);
    } catch (e) {
      setErroJulgamento(mensagem(e, 'Não foi possível julgar o recurso.'));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div className="page-header-titles">
          <div className="breadcrumb">CAM/SECOGE</div>
          <h1>Análise de recursos</h1>
        </div>
        <label className="select-field">
          <span className="select-field-label">Competência publicada</span>
          <select
            className="select-control"
            value={selecionada}
            disabled={competencias.length === 0}
            onChange={(event) => setSelecionada(event.target.value)}
          >
            {competencias.length === 0 && <option value="">Nenhuma</option>}
            {competencias.map((item) => (
              <option key={chave(item)} value={chave(item)}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label className="select-field">
          <span className="select-field-label">Situação</span>
          <select className="select-control" value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="">Todas</option>
            <option value="aberto">Aberto</option>
            <option value="deferido">Deferido</option>
            <option value="indeferido">Indeferido</option>
          </select>
        </label>
      </div>

      {erro && <p className="form-normativa-erro">{erro}</p>}

      {carregando ? (
        <div className="empty-state">Carregando…</div>
      ) : recursos.length === 0 ? (
        <div className="empty-state">Nenhum recurso nesta competência.</div>
      ) : (
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Avaliado</th>
                <th>Indicador</th>
                <th>Motivo</th>
                <th className="cell-num">Valor</th>
                <th>Situação</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {recursos.map((item) => (
                <tr key={item.id}>
                  <td>
                    <div className="cell-strong">{item.avaliado_nome}</div>
                    <div className="helper-text">{quando(item.apresentado_em)}</div>
                  </td>
                  <td>{item.indicador_nome}</td>
                  <td>{item.motivo}</td>
                  <td className="cell-num">{exibir(item.valor_original)}</td>
                  <td>
                    <span className={`badge ${SELO[item.status]}`}>
                      <span className="badge-dot" />
                      {STATUS[item.status]}
                    </span>
                    {item.justificativa && <div className="helper-text">{item.justificativa}</div>}
                  </td>
                  <td>
                    {item.status === 'aberto' && (
                      <button type="button" className="btn btn-sm" onClick={() => abrir(item)}>
                        Julgar
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {julgando && (
        <div className="modal-overlay" onClick={() => !enviando && setJulgando(null)}>
          <div className="modal-panel" onClick={(event) => event.stopPropagation()}>
            <div className="modal-header">
              <div>
                <div className="helper-text">{julgando.avaliado_nome}</div>
                <h2>{julgando.indicador_nome}</h2>
              </div>
              <button
                className="modal-close"
                type="button"
                aria-label="Fechar"
                disabled={enviando}
                onClick={() => setJulgando(null)}
              >
                ✕
              </button>
            </div>
            <div className="modal-body">
              <p>{julgando.motivo}</p>
              <p className="helper-text">Valor original: {exibir(julgando.valor_original)}</p>
              {erroJulgamento && <p className="form-normativa-erro">{erroJulgamento}</p>}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14, marginTop: 12 }}>
              <div className="form-field">
                <label htmlFor="decisao-recurso">Decisão</label>
                <select
                  id="decisao-recurso"
                  value={decisao}
                  onChange={(event) => setDecisao(event.target.value as 'deferido' | 'indeferido' | '')}
                >
                  <option value="">Selecione</option>
                  <option value="deferido">Deferido</option>
                  <option value="indeferido">Indeferido</option>
                </select>
              </div>
              {decisao === 'deferido' && (
                <div className="form-field">
                  <label htmlFor="valor-corrigido">Valor corrigido</label>
                  <input
                    id="valor-corrigido"
                    inputMode="decimal"
                    value={valor}
                    onChange={(event) => setValor(event.target.value)}
                  />
                </div>
              )}
              <div className="form-field">
                <label htmlFor="justificativa-recurso">Justificativa</label>
                <textarea
                  id="justificativa-recurso"
                  value={justificativa}
                  onChange={(event) => setJustificativa(event.target.value)}
                />
              </div>
              </div>
              <div className="form-actions">
                <button type="button" className="btn" disabled={enviando} onClick={() => setJulgando(null)}>
                  Cancelar
                </button>
                <button type="button" className="btn btn-primary" disabled={enviando || !decisao} onClick={confirmar}>
                  {enviando ? 'Salvando…' : 'Julgar'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
