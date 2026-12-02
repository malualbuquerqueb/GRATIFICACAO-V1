import { useEffect, useMemo, useState } from 'react';
import { useApp } from '../context/AppContext';
import { StatusBadge } from '../components/StatusBadge';
import { api, ErroApi } from '../services/api';
import type { CompetenciaNormativa } from '../types/normativa';

const MESES = [
  '',
  'Janeiro',
  'Fevereiro',
  'Março',
  'Abril',
  'Maio',
  'Junho',
  'Julho',
  'Agosto',
  'Setembro',
  'Outubro',
  'Novembro',
  'Dezembro',
];

function identificador(ano: number, mes: number) {
  return `${ano}-${String(mes).padStart(2, '0')}`;
}

const ETAPAS = ['Aberto', 'Encerrado'] as const;

export function Fechamento() {
  const { registros, competenciaId, competencias, estadoCiclos, fecharCompetencia, abrirCiclo, autenticado } =
    useApp();
  const [confirmando, setConfirmando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState('');
  const [normativas, setNormativas] = useState<CompetenciaNormativa[]>([]);
  const [abrindoId, setAbrindoId] = useState('');
  const [erroAbertura, setErroAbertura] = useState('');

  useEffect(() => {
    if (!autenticado) {
      setNormativas([]);
      return;
    }
    let ativo = true;
    api
      .listarCompetenciasNormativa()
      .then((lista) => {
        if (ativo) setNormativas(lista);
      })
      .catch(() => {
        if (ativo) setNormativas([]);
      });
    return () => {
      ativo = false;
    };
  }, [autenticado]);

  const semCiclo = useMemo(() => {
    const comCiclo = new Set(competencias.map((ciclo) => ciclo.id));
    return normativas
      .filter((item) => !comCiclo.has(identificador(item.ano, item.mes)))
      .sort((a, b) => b.ano - a.ano || b.mes - a.mes);
  }, [normativas, competencias]);

  async function abrir(item: CompetenciaNormativa) {
    const id = identificador(item.ano, item.mes);
    setAbrindoId(id);
    setErroAbertura('');
    try {
      await abrirCiclo(item.ano, item.mes);
    } catch (e) {
      const mensagem =
        e instanceof ErroApi
          ? Object.values(e.campos).flat().join(' ')
          : 'Não foi possível abrir o ciclo.';
      setErroAbertura(mensagem || 'Não foi possível abrir o ciclo.');
    } finally {
      setAbrindoId('');
    }
  }

  const competencia = competencias.find((c) => c.id === competenciaId);
  const registrosCompetencia = useMemo(
    () => registros.filter((r) => r.competenciaId === competenciaId),
    [registros, competenciaId],
  );

  const preenchidos = registrosCompetencia.filter((r) => r.valorInformado !== null).length;
  const pendentes = registrosCompetencia.filter((r) => r.status === 'Rascunho' || r.valorInformado === null);
  const enviados = registrosCompetencia.filter((r) => r.status === 'Enviado');

  const indexAtual = competencia ? ETAPAS.indexOf(competencia.status) : 0;
  const jaEncerrado = competencia?.status === 'Encerrado';

  async function confirmarFechamento() {
    setEnviando(true);
    setErro('');
    try {
      await fecharCompetencia(competenciaId);
      setConfirmando(false);
    } catch (e) {
      const mensagem =
        e instanceof ErroApi
          ? Object.values(e.campos).flat().join(' ')
          : 'Não foi possível encerrar o ciclo.';
      setErro(mensagem || 'Não foi possível encerrar o ciclo.');
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div className="page-header-titles">
          <div className="breadcrumb">SEAB/CAM — Monitoramento</div>
          <h1>Fechamento da competência — {competencia?.label ?? 'sem ciclo'}</h1>
        </div>
        <div className="page-header-actions">
          <button
            className="btn btn-primary"
            type="button"
            disabled={!competencia || jaEncerrado || estadoCiclos !== 'pronto'}
            onClick={() => {
              setErro('');
              setConfirmando(true);
            }}
          >
            {jaEncerrado ? 'Competência já encerrada' : 'Fechar competência'}
          </button>
        </div>
      </div>

      {estadoCiclos === 'carregando' && <div className="empty-state">Carregando ciclos de avaliação.</div>}
      {estadoCiclos === 'erro' && (
        <div className="empty-state">Não foi possível carregar os ciclos de avaliação.</div>
      )}
      {estadoCiclos === 'pronto' && !competencia && semCiclo.length === 0 && (
        <div className="empty-state">Não há ciclo de avaliação para exibir. Abra um ciclo antes do fechamento.</div>
      )}

      {semCiclo.length > 0 && (
        <div className="section">
          <div className="section-title">
            Competências sem ciclo
            <span className="hint">{semCiclo.length}</span>
          </div>
          {erroAbertura && <p className="helper-text">{erroAbertura}</p>}
          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Competência</th>
                  <th>Normativa</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {semCiclo.map((item) => {
                  const id = identificador(item.ano, item.mes);
                  return (
                    <tr key={id}>
                      <td>
                        <div className="cell-strong">
                          {MESES[item.mes]}/{item.ano}
                        </div>
                      </td>
                      <td>{item.normativa_codigo}</td>
                      <td>
                        <button
                          className="btn btn-primary"
                          type="button"
                          disabled={abrindoId === id}
                          onClick={() => void abrir(item)}
                        >
                          {abrindoId === id ? 'Abrindo…' : 'Abrir ciclo'}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {competencia && (
        <>
          <div className="section">
            <div className="section-title">Ciclo da competência</div>
            <div className="flow-track">
              {ETAPAS.map((etapa, idx) => (
                <span key={etapa} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span
                    className={`flow-step${etapa === competencia.status ? ' active' : idx < indexAtual ? ' done' : ''}`}
                  >
                    {etapa}
                  </span>
                  {idx < ETAPAS.length - 1 && <span className="flow-arrow">→</span>}
                </span>
              ))}
            </div>
          </div>

          <div className="cards-row">
            <div className="stat-card">
              <div className="stat-label">Indicadores preenchidos</div>
              <div className="stat-value">
                {preenchidos}/{registrosCompetencia.length}
              </div>
            </div>
            <div className="stat-card">
              <div className="stat-label">Pendentes</div>
              <div className="stat-value">{pendentes.length}</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">Enviados</div>
              <div className="stat-value">{enviados.length}</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">{jaEncerrado ? 'Encerrado em' : 'Aberto em'}</div>
              <div className="stat-value" style={{ fontSize: 18 }}>
                {(jaEncerrado ? competencia.encerradoEm : competencia.abertoEm) || '—'}
              </div>
            </div>
          </div>

          {jaEncerrado && (
            <div className="section">
              <span className="tag-locked">
                🔒 Competência encerrada — valores utilizados no cálculo bloqueados para alterações operacionais
              </span>
            </div>
          )}

          <div className="section">
            <div className="section-title">
              Pendências para o fechamento
              <span className="hint">{pendentes.length} indicador(es)</span>
            </div>
            {pendentes.length === 0 ? (
              <div className="empty-state">Todos os indicadores desta competência foram tratados.</div>
            ) : (
              <div className="data-table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Indicador</th>
                      <th>Avaliado</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pendentes.map((r) => (
                      <tr key={r.id}>
                        <td>
                          <div className="cell-strong">{r.indicadorNome}</div>
                          <div className="cell-muted">{r.indicadorCodigo}</div>
                        </td>
                        <td>{r.avaliadoNome || r.responsavel || '—'}</td>
                        <td>
                          <StatusBadge status={r.status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {confirmando && competencia && (
        <div className="modal-overlay" onClick={() => !enviando && setConfirmando(false)}>
          <div className="modal-panel" style={{ width: 440 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2>Confirmar fechamento</h2>
              <button className="modal-close" type="button" onClick={() => setConfirmando(false)} disabled={enviando}>
                ✕
              </button>
            </div>
            <div className="modal-body">
              {pendentes.length > 0 ? (
                <p className="helper-text">
                  Há <strong>{pendentes.length}</strong> lançamento(s) em rascunho ou sem valor. Eles ficam de fora
                  do cálculo. O ciclo pode ser encerrado assim mesmo e não reabre. Confirme para encerrar a
                  competência <strong>{competencia.label}</strong>.
                </p>
              ) : (
                <p className="helper-text">
                  Ao fechar a competência <strong>{competencia.label}</strong>, os lançamentos ficam bloqueados e o
                  ciclo não reabre.
                </p>
              )}
              {erro && <p className="helper-text">{erro}</p>}
            </div>
            <div className="modal-footer">
              <button className="btn" type="button" onClick={() => setConfirmando(false)} disabled={enviando}>
                Cancelar
              </button>
              <button className="btn btn-primary" type="button" onClick={() => void confirmarFechamento()} disabled={enviando}>
                {enviando ? 'Encerrando…' : 'Confirmar fechamento'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
