import { useEffect, useState } from 'react';
import { useApp } from '../context/AppContext';
import { api, ErroApi } from '../services/api';
import type { CompetenciaPublicada, MinhaPontuacao as Pontuacao, Recurso } from '../services/api';
import type { IndicadorPublicado } from '../services/api';
import { podeApresentarRecurso } from '../utils/permissoes';

const FORMA: Record<string, string> = {
  proporcao: 'Proporção da meta',
  media_subindicadores: 'Média dos subindicadores',
  nota_informada: 'Nota informada',
};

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

const PRAZO_DIAS = 5;

function exibir(valor: string | null) {
  if (valor == null || valor === '') return '—';
  const numero = Number(valor);
  if (Number.isNaN(numero)) return valor;
  return numero.toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}

function chave(item: CompetenciaPublicada) {
  return `${item.ano}-${item.mes}`;
}

function mensagem(erro: unknown, reserva: string) {
  if (erro instanceof ErroApi) {
    return Object.values(erro.campos).flat().join(' ') || reserva;
  }
  return reserva;
}

function prazoDaPublicacao(publicadaEm: string | null) {
  if (!publicadaEm) return { dentro: false, dias: 0 };
  const publicada = new Date(publicadaEm);
  if (Number.isNaN(publicada.getTime())) return { dentro: false, dias: 0 };
  const inicio = new Date(publicada.getFullYear(), publicada.getMonth(), publicada.getDate());
  const limite = new Date(inicio);
  limite.setDate(limite.getDate() + PRAZO_DIAS);
  const agora = new Date();
  const hoje = new Date(agora.getFullYear(), agora.getMonth(), agora.getDate());
  const dias = Math.round((limite.getTime() - hoje.getTime()) / 86_400_000);
  return { dentro: dias >= 0, dias };
}

function textoPrazo(dias: number) {
  if (dias <= 0) return 'último dia';
  if (dias === 1) return '1 dia';
  return `${dias} dias`;
}

function quando(iso: string | null) {
  if (!iso) return '—';
  const data = new Date(iso);
  if (Number.isNaN(data.getTime())) return iso;
  return data.toLocaleString('pt-BR');
}

export function MinhaPontuacao() {
  const { autenticado, cadastro, usuarioLogado } = useApp();
  const pode = podeApresentarRecurso(usuarioLogado);
  const [competencias, setCompetencias] = useState<CompetenciaPublicada[]>([]);
  const [selecionada, setSelecionada] = useState('');
  const [pontuacao, setPontuacao] = useState<Pontuacao | null>(null);
  const [recursos, setRecursos] = useState<Recurso[]>([]);
  const [carregandoLista, setCarregandoLista] = useState(false);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState('');
  const [recursoDe, setRecursoDe] = useState<IndicadorPublicado | null>(null);
  const [motivo, setMotivo] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [erroRecurso, setErroRecurso] = useState('');

  useEffect(() => {
    if (!autenticado) {
      setCompetencias([]);
      return;
    }
    let ativo = true;
    setCarregandoLista(true);
    setErro('');
    api
      .listarCompetenciasPublicadas()
      .then((lista) => {
        if (!ativo) return;
        setCompetencias(lista);
        setSelecionada((atual) => atual || (lista[0] ? chave(lista[0]) : ''));
      })
      .catch((e: unknown) => {
        if (!ativo) return;
        setCompetencias([]);
        setErro(mensagem(e, 'Não foi possível carregar as competências publicadas.'));
      })
      .finally(() => {
        if (ativo) setCarregandoLista(false);
      });
    return () => {
      ativo = false;
    };
  }, [autenticado]);

  useEffect(() => {
    if (!autenticado || !selecionada) {
      setPontuacao(null);
      setRecursos([]);
      return;
    }
    const [ano, mes] = selecionada.split('-').map(Number);
    let ativo = true;
    setCarregando(true);
    setErro('');
    setPontuacao(null);
    api
      .minhaPontuacao(ano, mes)
      .then((dados) => {
        if (ativo) setPontuacao(dados);
      })
      .catch((e: unknown) => {
        if (!ativo) return;
        setPontuacao(null);
        setErro(mensagem(e, 'Não foi possível carregar a sua pontuação.'));
      })
      .finally(() => {
        if (ativo) setCarregando(false);
      });
    if (!pode) {
      setRecursos([]);
      return () => {
        ativo = false;
      };
    }
    api
      .listarRecursos({ ano, mes })
      .then((lista) => {
        if (ativo) setRecursos(lista);
      })
      .catch(() => {
        if (ativo) setRecursos([]);
      });
    return () => {
      ativo = false;
    };
  }, [autenticado, selecionada, pode]);

  const competenciaAtual = competencias.find((item) => chave(item) === selecionada) ?? null;
  const prazo = prazoDaPublicacao(competenciaAtual?.publicada_em ?? null);
  const noPrazo = pode && prazo.dentro;

  function nomeUnidade(id: string) {
    if (!id) return '—';
    return cadastro.unidades.find((item) => item.id === id)?.nome ?? id;
  }

  function nomeDistrito(id: string) {
    if (!id) return '—';
    return cadastro.distritos.find((item) => item.id === id)?.nome ?? id;
  }

  function recursoDo(codigo: string) {
    return recursos.find((item) => item.indicador_codigo === codigo);
  }

  function abrir(item: IndicadorPublicado) {
    setRecursoDe(item);
    setMotivo('');
    setErroRecurso('');
  }

  async function enviarRecurso() {
    if (!pontuacao || !recursoDe) return;
    if (!motivo.trim()) {
      setErroRecurso('Informe o motivo do recurso.');
      return;
    }
    setEnviando(true);
    setErroRecurso('');
    try {
      await api.apresentarRecurso({
        ano: pontuacao.ano,
        mes: pontuacao.mes,
        indicador_codigo: recursoDe.indicador_codigo,
        motivo: motivo.trim(),
      });
      const lista = await api.listarRecursos({ ano: pontuacao.ano, mes: pontuacao.mes });
      setRecursos(lista);
      setRecursoDe(null);
    } catch (e) {
      setErroRecurso(mensagem(e, 'Não foi possível apresentar o recurso.'));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div className="page-header-titles">
          <div className="breadcrumb">Resultado publicado</div>
          <h1>Minha pontuação</h1>
        </div>
        <label className="select-field">
          <span className="select-field-label">Competência publicada</span>
          <select
            className="select-control"
            value={selecionada}
            disabled={carregandoLista || competencias.length === 0}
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
      </div>

      {erro && <p className="form-normativa-erro">{erro}</p>}

      {carregandoLista || carregando ? (
        <div className="empty-state">Carregando…</div>
      ) : pontuacao ? (
        <>
          <div className="cards-row">
            <div className="stat-card accent">
              <div className="stat-label">Sua nota</div>
              <div className="stat-value">{exibir(pontuacao.nota)}</div>
              <div className="stat-sub">{pontuacao.avaliado_nome}</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">Nota da unidade</div>
              <div className="stat-value">{exibir(pontuacao.nota_unidade)}</div>
              <div className="stat-sub">{nomeUnidade(pontuacao.unidade_id)}</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">Nota do distrito</div>
              <div className="stat-value">{exibir(pontuacao.nota_distrito)}</div>
              <div className="stat-sub">{nomeDistrito(pontuacao.distrito_id)}</div>
            </div>
          </div>

          <div className="section">
            <div className="section-title">
              Indicadores
              <span className="hint">
                Valor, meta, peso, pontos e a regra usada
                {noPrazo ? ` · Prazo restante: ${textoPrazo(prazo.dias)}` : ''}
                {pode && competenciaAtual && !prazo.dentro ? ' · Prazo de recurso encerrado' : ''}
              </span>
            </div>
            {pontuacao.indicadores.length === 0 ? (
              <div className="empty-state">Nenhum indicador nesta competência.</div>
            ) : (
              <div className="data-table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Indicador</th>
                      <th className="cell-num">Valor</th>
                      <th className="cell-num">Meta</th>
                      <th className="cell-num">Peso</th>
                      <th className="cell-num">Pontos</th>
                      {noPrazo && <th>Recurso</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {pontuacao.indicadores.map((item) => {
                      const existente = recursoDo(item.indicador_codigo);
                      return (
                        <tr key={item.indicador_codigo}>
                          <td>
                            <div className="cell-strong">{item.indicador_nome}</div>
                            <div className="helper-text">
                              {FORMA[item.forma_calculo] ?? item.forma_calculo}
                            </div>
                            {item.regra && <div className="helper-text">{item.regra}</div>}
                          </td>
                          <td className="cell-num">{exibir(item.valor)}</td>
                          <td className="cell-num">{exibir(item.meta)}</td>
                          <td className="cell-num">{exibir(item.peso)}</td>
                          <td className="cell-num">{exibir(item.pontos)}</td>
                          {noPrazo && (
                            <td>
                              {existente ? (
                                <span className={`badge ${SELO[existente.status]}`}>
                                  <span className="badge-dot" />
                                  {STATUS[existente.status]}
                                </span>
                              ) : (
                                <button type="button" className="btn btn-sm" onClick={() => abrir(item)}>
                                  Apresentar recurso
                                </button>
                              )}
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {pode && (
            <div className="section">
              <div className="section-title">
                Meus recursos
                <span className="hint">Nesta competência</span>
              </div>
              {recursos.length === 0 ? (
                <div className="empty-state">Você ainda não apresentou recurso nesta competência.</div>
              ) : (
                <div className="data-table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Indicador</th>
                        <th>Motivo</th>
                        <th>Situação</th>
                        <th>Julgamento</th>
                      </tr>
                    </thead>
                    <tbody>
                      {recursos.map((item) => (
                        <tr key={item.id}>
                          <td>
                            <div className="cell-strong">{item.indicador_nome}</div>
                            <div className="helper-text">{quando(item.apresentado_em)}</div>
                          </td>
                          <td>{item.motivo}</td>
                          <td>
                            <span className={`badge ${SELO[item.status]}`}>
                              <span className="badge-dot" />
                              {STATUS[item.status]}
                            </span>
                          </td>
                          <td>
                            {item.status === 'aberto' ? (
                              '—'
                            ) : (
                              <>
                                <div>{item.justificativa || '—'}</div>
                                {item.valor_corrigido && (
                                  <div className="helper-text">Valor corrigido: {exibir(item.valor_corrigido)}</div>
                                )}
                              </>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </>
      ) : (
        !erro && <div className="empty-state">Nenhuma competência publicada.</div>
      )}

      {recursoDe && (
        <div className="modal-overlay" onClick={() => !enviando && setRecursoDe(null)}>
          <div className="modal-panel" onClick={(event) => event.stopPropagation()}>
            <div className="modal-header">
              <div>
                <div className="helper-text">Recurso · prazo restante: {textoPrazo(prazo.dias)}</div>
                <h2>{recursoDe.indicador_nome}</h2>
              </div>
              <button
                className="modal-close"
                type="button"
                onClick={() => setRecursoDe(null)}
                disabled={enviando}
                aria-label="Fechar"
              >
                ✕
              </button>
            </div>
            <div className="modal-body">
              {erroRecurso && <p className="form-normativa-erro">{erroRecurso}</p>}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <div className="form-field">
                  <label htmlFor="motivo-recurso">Motivo</label>
                  <textarea
                    id="motivo-recurso"
                    value={motivo}
                    onChange={(event) => setMotivo(event.target.value)}
                    placeholder="Descreva por que este indicador deve ser revisto"
                  />
                </div>
              </div>
              <div className="form-actions">
                <button type="button" className="btn" onClick={() => setRecursoDe(null)} disabled={enviando}>
                  Cancelar
                </button>
                <button type="button" className="btn btn-primary" onClick={enviarRecurso} disabled={enviando}>
                  {enviando ? 'Enviando…' : 'Apresentar recurso'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
