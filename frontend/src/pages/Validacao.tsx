import { useEffect, useState } from 'react';
import { useApp } from '../context/AppContext';
import { api, ErroApi } from '../services/api';
import type { IndicadorApurado, ResultadosApuracao } from '../services/api';

const MOTIVOS: Record<string, string> = {
  sem_valor: 'sem valor informado',
  sem_meta: 'sem meta',
  sem_valor_e_meta: 'sem valor e sem meta',
  sem_regra: 'sem regra de cálculo',
  sem_filhos: 'média sem subindicadores',
  forma_desconhecida: 'forma de cálculo desconhecida',
};

const FORMAS: Record<string, string> = {
  proporcao: 'Proporção da meta',
  media_subindicadores: 'Média dos subindicadores',
  nota_informada: 'Nota informada',
};

const NIVEIS: Record<string, string> = {
  indicador: 'Indicador',
  subindicador: 'Subindicador',
  sub_subindicador: 'Sub-subindicador',
};

function exibir(valor: string | null, casas = 1) {
  if (valor == null || valor === '') return '—';
  const numero = Number(valor);
  if (Number.isNaN(numero)) return valor;
  return numero.toLocaleString('pt-BR', {
    minimumFractionDigits: casas,
    maximumFractionDigits: casas,
  });
}

function situacaoIndicador(item: IndicadorApurado) {
  if (item.pendente_zerar) return 'Será zerado';
  if (item.zerado) return 'Zerado';
  if (item.motivo === 'depende_de_pendencia') return 'Aguardando subindicadores';
  return 'Calculado';
}

function mensagemErro(erro: unknown, reserva: string) {
  if (erro instanceof ErroApi) {
    const texto = Object.values(erro.campos).flat().join(' ');
    return texto || reserva;
  }
  return reserva;
}

export function Validacao() {
  const { competenciaId, competencias, cadastro, autenticado } = useApp();
  const [resultado, setResultado] = useState<ResultadosApuracao | null>(null);
  const [carregando, setCarregando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState('');
  const [confirmado, setConfirmado] = useState(false);

  const competencia = competencias.find((item) => item.id === competenciaId);
  const encerrado = competencia?.status === 'Encerrado';

  useEffect(() => {
    if (!autenticado || !competencia) {
      setResultado(null);
      return;
    }
    let ativo = true;
    setCarregando(true);
    setErro('');
    setResultado(null);
    setConfirmado(false);
    api
      .listarResultados(competencia.ano, competencia.mes)
      .then((dados) => {
        if (!ativo) return;
        setResultado(dados);
        setConfirmado(false);
      })
      .catch((e: unknown) => {
        if (!ativo) return;
        setResultado(null);
        setErro(mensagemErro(e, 'Não foi possível carregar os resultados.'));
      })
      .finally(() => {
        if (ativo) setCarregando(false);
      });
    return () => {
      ativo = false;
    };
  }, [autenticado, competencia?.ano, competencia?.mes]);

  function nomeUnidade(id: string) {
    if (!id) return '—';
    return cadastro.unidades.find((item) => item.id === id)?.nome ?? id;
  }

  function nomeDistrito(id: string) {
    if (!id) return '—';
    return cadastro.distritos.find((item) => item.id === id)?.nome ?? id;
  }

  async function calcular() {
    if (!competencia) return;
    setEnviando(true);
    setErro('');
    try {
      const dados = await api.calcularCiclo(competencia.id);
      setResultado(dados);
      setConfirmado(false);
    } catch (e) {
      setErro(mensagemErro(e, 'Não foi possível calcular a competência.'));
    } finally {
      setEnviando(false);
    }
  }

  async function homologar() {
    if (!competencia) return;
    setEnviando(true);
    setErro('');
    try {
      const dados = await api.homologarCiclo(competencia.id, true);
      setResultado(dados);
      setConfirmado(false);
    } catch (e) {
      setErro(mensagemErro(e, 'Não foi possível homologar a competência.'));
    } finally {
      setEnviando(false);
    }
  }

  const publicada = resultado?.publicada === true;
  const calculada = resultado?.situacao === 'calculada' || publicada;
  const pendencias = resultado?.pendencias ?? [];
  const podeHomologar = calculada && !publicada && (pendencias.length === 0 || confirmado);

  return (
    <div>
      <div className="page-header">
        <div className="page-header-titles">
          <div className="breadcrumb">CAM/SECOGE</div>
          <h1>Homologação — {competencia?.label ?? 'sem ciclo'}</h1>
        </div>
        <div className="page-header-actions">
          <button
            className="btn"
            type="button"
            disabled={!encerrado || publicada || enviando}
            onClick={() => void calcular()}
          >
            {enviando && !calculada ? 'Calculando…' : calculada ? 'Calcular novamente' : 'Calcular'}
          </button>
          <button
            className="btn btn-primary"
            type="button"
            disabled={!podeHomologar || enviando}
            onClick={() => void homologar()}
          >
            {publicada ? 'Competência publicada' : enviando ? 'Homologando…' : 'Homologar'}
          </button>
        </div>
      </div>

      {carregando && <div className="empty-state">Carregando resultados da competência.</div>}
      {erro && <p className="form-normativa-erro">{erro}</p>}

      {!carregando && !encerrado && (
        <div className="empty-state">Encerre o ciclo antes de calcular e homologar os resultados.</div>
      )}

      {!carregando && encerrado && !calculada && !erro && (
        <div className="empty-state">Calcule a competência para ver as notas e as pendências de zerar.</div>
      )}

      {publicada && (
        <div className="section">
          <span className="tag-locked">Competência publicada. A publicação acontece ao homologar, sem uma etapa à parte.</span>
        </div>
      )}

      {calculada && pendencias.length > 0 && !publicada && (
        <div className="alerta">
          <strong>{pendencias.length} indicador(es) ficarão zerados.</strong>
          <p>
            Não há valor ou meta para calcular. A nota deles entra como zero só depois desta confirmação. Médias que
            dependem desses indicadores são recalculadas na homologação.
          </p>
          <ul>
            {pendencias.map((item) => (
              <li key={`${item.avaliado_id}-${item.indicador_id}`}>
                {item.avaliado_nome || item.avaliado_id} — {item.indicador_codigo} {item.indicador_nome} (
                {MOTIVOS[item.motivo] ?? item.motivo})
              </li>
            ))}
          </ul>
          <label>
            <input
              type="checkbox"
              checked={confirmado}
              onChange={(evento) => setConfirmado(evento.target.checked)}
            />
            Confirmo que estes indicadores ficarão zerados.
          </label>
        </div>
      )}

      {calculada && (
        <>
          <div className="section">
            <div className="section-title">
              Notas dos avaliados
              <span className="hint">{resultado?.avaliados.length ?? 0}</span>
            </div>
            {resultado?.avaliados.length === 0 ? (
              <div className="empty-state">Nenhum avaliado com lançamento nesta competência.</div>
            ) : (
              <div className="data-table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Avaliado</th>
                      <th>Unidade</th>
                      <th>Distrito</th>
                      <th className="cell-num">Nota</th>
                    </tr>
                  </thead>
                  <tbody>
                    {resultado?.avaliados.map((item) => (
                      <tr key={item.avaliado_id}>
                        <td className="cell-strong">{item.avaliado_nome || item.avaliado_id}</td>
                        <td>{nomeUnidade(item.unidade_id)}</td>
                        <td>{nomeDistrito(item.distrito_id)}</td>
                        <td className="cell-num">{exibir(item.nota)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="section">
            <div className="section-title">Detalhe por indicador</div>
            <div className="data-table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Avaliado</th>
                    <th>Indicador</th>
                    <th>Forma</th>
                    <th className="cell-num">Valor</th>
                    <th className="cell-num">Meta</th>
                    <th className="cell-num">Peso</th>
                    <th className="cell-num">Pontos</th>
                    <th>Situação</th>
                  </tr>
                </thead>
                <tbody>
                  {resultado?.avaliados.flatMap((avaliado) =>
                    avaliado.indicadores.map((item) => (
                      <tr key={`${avaliado.avaliado_id}-${item.indicador_id}`}>
                        <td>{avaliado.avaliado_nome || avaliado.avaliado_id}</td>
                        <td>
                          <div className="cell-strong">{item.indicador_nome}</div>
                          <div className="cell-muted">
                            {item.indicador_codigo}
                            {item.nivel ? ` · ${NIVEIS[item.nivel] ?? item.nivel}` : ''}
                          </div>
                        </td>
                        <td>{(FORMAS[item.forma_calculo] ?? item.forma_calculo) || '—'}</td>
                        <td className="cell-num">{exibir(item.valor, 2)}</td>
                        <td className="cell-num">{exibir(item.meta, 2)}</td>
                        <td className="cell-num">{exibir(item.peso_vigente, 2)}</td>
                        <td className="cell-num">{exibir(item.pontos)}</td>
                        <td>{situacaoIndicador(item)}</td>
                      </tr>
                    )),
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}