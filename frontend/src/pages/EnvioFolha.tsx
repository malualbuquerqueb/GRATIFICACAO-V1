import { useEffect, useState } from 'react';
import { api, ErroApi } from '../services/api';
import type { CompetenciaPublicada, RemessaFolha } from '../services/api';

function chave(item: CompetenciaPublicada) {
  return `${item.ano}-${item.mes}`;
}

function mensagem(erro: unknown, reserva: string) {
  if (erro instanceof ErroApi) {
    return Object.values(erro.campos).flat().join(' ') || reserva;
  }
  return reserva;
}

function quando(iso: string) {
  const data = new Date(iso);
  if (Number.isNaN(data.getTime())) return iso;
  return data.toLocaleString('pt-BR');
}

export function EnvioFolha() {
  const [competencias, setCompetencias] = useState<CompetenciaPublicada[]>([]);
  const [selecionada, setSelecionada] = useState('');
  const [remessas, setRemessas] = useState<RemessaFolha[]>([]);
  const [carregando, setCarregando] = useState(false);
  const [gerando, setGerando] = useState(false);
  const [erro, setErro] = useState('');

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
      setRemessas([]);
      return;
    }
    const [ano, mes] = selecionada.split('-').map(Number);
    let ativo = true;
    setCarregando(true);
    setErro('');
    api
      .listarRemessas(ano, mes)
      .then((lista) => {
        if (ativo) setRemessas(lista);
      })
      .catch((e: unknown) => {
        if (!ativo) return;
        setRemessas([]);
        setErro(mensagem(e, 'Não foi possível carregar o histórico.'));
      })
      .finally(() => {
        if (ativo) setCarregando(false);
      });
    return () => {
      ativo = false;
    };
  }, [selecionada]);

  async function gerar() {
    if (!selecionada) return;
    const [ano, mes] = selecionada.split('-').map(Number);
    setGerando(true);
    setErro('');
    try {
      await api.gerarRemessa(ano, mes);
      const lista = await api.listarRemessas(ano, mes);
      setRemessas(lista);
    } catch (e) {
      setErro(mensagem(e, 'Não foi possível gerar a remessa.'));
    } finally {
      setGerando(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div className="page-header-titles">
          <div className="breadcrumb">CAM/SECOGE</div>
          <h1>Envio para a folha</h1>
        </div>
        <label className="select-field">
          <span className="select-field-label">Competência publicada</span>
          <select
            className="select-control"
            value={selecionada}
            disabled={competencias.length === 0 || gerando}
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
        <div className="page-header-actions">
          <button type="button" className="btn btn-primary" disabled={!selecionada || gerando} onClick={gerar}>
            {gerando ? 'Gerando…' : 'Gerar remessa'}
          </button>
        </div>
      </div>

      <p className="helper-text">
        O arquivo é o CSV da competência, sem valor em reais. Avaliado com recurso em aberto fica de fora. A remessa
        gerada não é editada.
      </p>

      {erro && <p className="form-normativa-erro">{erro}</p>}

      <div className="section">
        <div className="section-title">Histórico</div>
        {carregando ? (
          <div className="empty-state">Carregando…</div>
        ) : remessas.length === 0 ? (
          <div className="empty-state">Nenhuma remessa gerada para esta competência.</div>
        ) : (
          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Gerada em</th>
                  <th>Usuário</th>
                  <th>Arquivo</th>
                  <th className="cell-num">Linhas</th>
                  <th className="cell-num">Fora da remessa</th>
                </tr>
              </thead>
              <tbody>
                {remessas.map((item) => (
                  <tr key={item.id}>
                    <td>{quando(item.gerada_em)}</td>
                    <td>{item.usuario_nome}</td>
                    <td>{item.arquivo}</td>
                    <td className="cell-num">{item.quantidade_linhas}</td>
                    <td className="cell-num">{item.quantidade_fora}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
