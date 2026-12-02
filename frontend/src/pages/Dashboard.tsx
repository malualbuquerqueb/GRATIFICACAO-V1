import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import { StatusBadge } from '../components/StatusBadge';
import { api, ErroApi } from '../services/api';
import type { ResumoApuracao } from '../services/api';
import { labelEscopo } from '../utils/escopo';
import { podeExportarResultados } from '../utils/permissoes';

function exibir(valor: string | null) {
  if (valor == null || valor === '') return '—';
  const numero = Number(valor);
  if (Number.isNaN(numero)) return valor;
  return numero.toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}

const SITUACAO: Record<ResumoApuracao['situacao'], string> = {
  nao_calculada: 'Não calculada',
  calculada: 'Calculada',
  publicada: 'Publicada',
};

export function Dashboard() {
  const { perfilAtual, competenciaId, competencias, cadastro, autenticado, usuarioLogado } = useApp();
  const navigate = useNavigate();
  const competencia = competencias.find((item) => item.id === competenciaId);
  const [resumo, setResumo] = useState<ResumoApuracao | null>(null);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState('');
  const [exportando, setExportando] = useState(false);
  const [erroExportacao, setErroExportacao] = useState('');
  const podeExportar = podeExportarResultados(usuarioLogado);

  async function exportar() {
    if (!competencia) return;
    setExportando(true);
    setErroExportacao('');
    try {
      await api.exportarResultados(competencia.ano, competencia.mes);
    } catch (e: unknown) {
      const mensagem =
        e instanceof ErroApi
          ? Object.values(e.campos).flat().join(' ')
          : 'Não foi possível exportar o CSV.';
      setErroExportacao(mensagem || 'Não foi possível exportar o CSV.');
    } finally {
      setExportando(false);
    }
  }

  useEffect(() => {
    if (!autenticado || !competencia) {
      setResumo(null);
      return;
    }
    let ativo = true;
    setCarregando(true);
    setErro('');
    setResumo(null);
    api
      .resumoApuracao(competencia.ano, competencia.mes)
      .then((dados) => {
        if (ativo) setResumo(dados);
      })
      .catch((e: unknown) => {
        if (!ativo) return;
        setResumo(null);
        const mensagem =
          e instanceof ErroApi
            ? Object.values(e.campos).flat().join(' ')
            : 'Não foi possível carregar o resumo da apuração.';
        setErro(mensagem || 'Não foi possível carregar o resumo da apuração.');
      })
      .finally(() => {
        if (ativo) setCarregando(false);
      });
    return () => {
      ativo = false;
    };
  }, [autenticado, competencia?.ano, competencia?.mes]);

  function nomeUnidade(id: string) {
    return cadastro.unidades.find((item) => item.id === id)?.nome ?? id;
  }

  function nomeDistrito(id: string) {
    return cadastro.distritos.find((item) => item.id === id)?.nome ?? id;
  }

  const situacao = resumo?.publicada ? 'publicada' : (resumo?.situacao ?? 'nao_calculada');

  return (
    <div>
      <div className="page-header">
        <div className="page-header-titles">
          <div className="breadcrumb">Painel geral</div>
          <h1>Dashboard — {labelEscopo(perfilAtual, cadastro)}</h1>
        </div>
        <div className="page-header-actions">
          {podeExportar && (
            <button
              className="btn btn-primary"
              type="button"
              disabled={!competencia || exportando}
              onClick={() => void exportar()}
            >
              {exportando ? 'Exportando…' : 'Exportar CSV'}
            </button>
          )}
          <button className="btn" type="button" onClick={() => navigate('/indicadores')}>
            Ver indicadores
          </button>
        </div>
      </div>

      {erroExportacao && <p className="form-normativa-erro">{erroExportacao}</p>}

      <div className="section">
        <div className="section-title">
          Situação da competência
          <span className="hint">Notas vindas da apuração</span>
        </div>
        <div className="definition-list">
          <div>
            <dt>Competência</dt>
            <dd>{competencia?.label ?? '—'}</dd>
          </div>
          <div>
            <dt>Ciclo</dt>
            <dd>
              <StatusBadge status={competencia?.status ?? 'Aberto'} />
            </dd>
          </div>
          <div>
            <dt>Encerramento</dt>
            <dd>{competencia ? competencia.encerradoEm || 'Ciclo em aberto' : '—'}</dd>
          </div>
          <div>
            <dt>Apuração</dt>
            <dd>{carregando ? 'Carregando…' : SITUACAO[situacao]}</dd>
          </div>
        </div>
      </div>

      {erro && <p className="form-normativa-erro">{erro}</p>}

      <div className="section">
        <div className="section-title">
          Notas das unidades
          <span className="hint">Média das notas dos avaliados da unidade</span>
        </div>
        {erro || carregando ? null : !resumo || resumo.unidades.length === 0 ? (
          <div className="empty-state">
            {situacao === 'nao_calculada'
              ? 'A apuração desta competência ainda não foi calculada.'
              : 'Nenhuma unidade no seu escopo.'}
          </div>
        ) : (
          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Unidade</th>
                  <th>Distrito</th>
                  <th className="cell-num">Avaliados</th>
                  <th className="cell-num">Nota</th>
                </tr>
              </thead>
              <tbody>
                {resumo.unidades.map((item) => (
                  <tr key={item.unidade_id}>
                    <td className="cell-strong">{nomeUnidade(item.unidade_id)}</td>
                    <td>{nomeDistrito(item.distrito_id)}</td>
                    <td className="cell-num">{item.quantidade}</td>
                    <td className="cell-num">{exibir(item.nota)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="section">
        <div className="section-title">
          Notas dos distritos
          <span className="hint">Média das notas dos avaliados do distrito</span>
        </div>
        {erro || carregando ? null : !resumo || resumo.distritos.length === 0 ? (
          <div className="empty-state">
            {situacao === 'nao_calculada'
              ? 'A apuração desta competência ainda não foi calculada.'
              : 'Nenhum distrito no seu escopo.'}
          </div>
        ) : (
          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Distrito</th>
                  <th className="cell-num">Avaliados</th>
                  <th className="cell-num">Nota</th>
                </tr>
              </thead>
              <tbody>
                {resumo.distritos.map((item) => (
                  <tr key={item.distrito_id}>
                    <td className="cell-strong">{nomeDistrito(item.distrito_id)}</td>
                    <td className="cell-num">{item.quantidade}</td>
                    <td className="cell-num">{exibir(item.nota)}</td>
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
