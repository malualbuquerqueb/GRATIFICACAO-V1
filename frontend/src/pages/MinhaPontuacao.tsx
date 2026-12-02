import { useEffect, useState } from 'react';
import { useApp } from '../context/AppContext';
import { api, ErroApi } from '../services/api';
import type { CompetenciaPublicada, MinhaPontuacao as Pontuacao } from '../services/api';

const FORMA: Record<string, string> = {
  proporcao: 'Proporção da meta',
  media_subindicadores: 'Média dos subindicadores',
  nota_informada: 'Nota informada',
};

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

export function MinhaPontuacao() {
  const { autenticado, cadastro } = useApp();
  const [competencias, setCompetencias] = useState<CompetenciaPublicada[]>([]);
  const [selecionada, setSelecionada] = useState('');
  const [pontuacao, setPontuacao] = useState<Pontuacao | null>(null);
  const [carregandoLista, setCarregandoLista] = useState(false);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState('');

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
    return () => {
      ativo = false;
    };
  }, [autenticado, selecionada]);

  function nomeUnidade(id: string) {
    if (!id) return '—';
    return cadastro.unidades.find((item) => item.id === id)?.nome ?? id;
  }

  function nomeDistrito(id: string) {
    if (!id) return '—';
    return cadastro.distritos.find((item) => item.id === id)?.nome ?? id;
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
              <span className="hint">Valor, meta, peso, pontos e a regra usada</span>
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
                    </tr>
                  </thead>
                  <tbody>
                    {pontuacao.indicadores.map((item) => (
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
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      ) : (
        !erro && <div className="empty-state">Nenhuma competência publicada.</div>
      )}
    </div>
  );
}
