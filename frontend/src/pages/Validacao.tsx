import { useMemo, useState } from 'react';
import { useApp } from '../context/AppContext';
import { StatusBadge } from '../components/StatusBadge';
import { IndicadorDetalhes } from '../components/IndicadorDetalhes';
import { labelEscopo } from '../utils/escopo';
import type { RegistroIndicador } from '../types';

export function Validacao() {
  const { registros, perfilAtual, competenciaId, competencias, cadastro } = useApp();
  const [detalhe, setDetalhe] = useState<RegistroIndicador | null>(null);

  const competencia = competencias.find((c) => c.id === competenciaId);

  const registrosCompetencia = useMemo(
    () => registros.filter((r) => r.competenciaId === competenciaId),
    [registros, competenciaId],
  );

  function nomeUnidade(id: string) {
    return cadastro.unidades.find((u) => u.id === id)?.nome ?? id;
  }

  function nomeDistrito(id: string) {
    return cadastro.distritos.find((d) => d.id === id)?.nome ?? id;
  }

  return (
    <div>
      <div className="page-header">
        <div className="page-header-titles">
          <div className="breadcrumb">{labelEscopo(perfilAtual, cadastro)}</div>
          <h1>Validação — {competencia?.label}</h1>
        </div>
      </div>

      <div className="section">
        <p className="helper-text">
          Consulta dos lançamentos da competência. A homologação fica no módulo de apuração.
        </p>
      </div>

      <div className="section">
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Indicador</th>
                <th>Avaliado</th>
                <th>Unidade</th>
                <th className="cell-num">Valor informado</th>
                <th className="cell-num">Meta</th>
                <th>Responsável</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {registrosCompetencia.map((r) => (
                <tr key={r.id}>
                  <td>
                    <div className="cell-strong">{r.indicadorNome}</div>
                    <div className="cell-muted">{r.indicadorCodigo}</div>
                  </td>
                  <td>{r.avaliadoNome || '—'}</td>
                  <td>
                    {r.unidadeId ? nomeUnidade(r.unidadeId) : '—'}
                    <div className="cell-muted">{r.distritoId ? nomeDistrito(r.distritoId) : ''}</div>
                  </td>
                  <td className="cell-num">{r.valorInformado !== null ? `${r.valorInformado}%` : '—'}</td>
                  <td className="cell-num">{r.meta != null ? `${r.meta}%` : '—'}</td>
                  <td>{r.responsavel || '—'}</td>
                  <td>
                    <StatusBadge status={r.status} />
                  </td>
                  <td>
                    <button className="btn-link" type="button" onClick={() => setDetalhe(r)}>
                      Histórico
                    </button>
                  </td>
                </tr>
              ))}
              {registrosCompetencia.length === 0 && (
                <tr>
                  <td colSpan={8}>
                    <div className="empty-state">Nenhum lançamento nesta competência.</div>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {detalhe && <IndicadorDetalhes registro={detalhe} onClose={() => setDetalhe(null)} />}
    </div>
  );
}
