import { useEffect, useState } from 'react';
import type { RegistroIndicador } from '../types';
import { useApp } from '../context/AppContext';
import { StatusBadge } from './StatusBadge';
import { api } from '../services/api';

interface Props {
  registro: RegistroIndicador;
  onClose: () => void;
}

export function IndicadorDetalhes({ registro, onClose }: Props) {
  const { cadastro } = useApp();
  const unidade = cadastro.unidades.find((u) => u.id === registro.unidadeId);
  const distrito = cadastro.distritos.find((d) => d.id === registro.distritoId);
  const [formula, setFormula] = useState('—');
  const [unidadeMedida, setUnidadeMedida] = useState('—');

  useEffect(() => {
    const [anoTexto, mesTexto] = registro.competenciaId.split('-');
    const ano = Number(anoTexto);
    const mes = Number(mesTexto);
    if (!ano || !mes) return;

    let ativo = true;
    api
      .listarIndicadoresParaColeta({ ano, mes })
      .then((lista) => {
        if (!ativo) return;
        const item = lista.find((indicador) => indicador.codigo === registro.indicadorCodigo);
        setFormula(item?.formula || '—');
        setUnidadeMedida(item?.unidade_medida || '—');
      })
      .catch(() => {
        if (!ativo) return;
        setFormula('—');
        setUnidadeMedida('—');
      });

    return () => {
      ativo = false;
    };
  }, [registro.competenciaId, registro.indicadorCodigo]);

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div>
            <div className="helper-text">{registro.indicadorCodigo}</div>
            <h2>{registro.indicadorNome}</h2>
          </div>
          <button className="modal-close" type="button" onClick={onClose} aria-label="Fechar">
            ✕
          </button>
        </div>
        <div className="modal-body">
          <div className="definition-list">
            <div>
              <dt>Avaliado</dt>
              <dd>{registro.avaliadoNome || '—'}</dd>
            </div>
            <div>
              <dt>Unidade</dt>
              <dd>{unidade?.nome || '—'}</dd>
            </div>
            <div>
              <dt>Distrito</dt>
              <dd>{distrito?.nome}</dd>
            </div>
            <div>
              <dt>Status</dt>
              <dd>
                <StatusBadge status={registro.status} />
              </dd>
            </div>
            <div>
              <dt>Responsável</dt>
              <dd>{registro.responsavel}</dd>
            </div>
            <div>
              <dt>Valor informado</dt>
              <dd>{registro.valorInformado !== null ? `${registro.valorInformado}%` : '—'}</dd>
            </div>
            <div>
              <dt>Meta</dt>
              <dd>{registro.meta != null ? `${registro.meta}%` : '—'}</dd>
            </div>
            <div>
              <dt>Unidade de medida</dt>
              <dd>{unidadeMedida}</dd>
            </div>
          </div>

          <div className="calc-box">
            <strong style={{ fontSize: 13 }}>Fórmula</strong>
            <p className="helper-text" style={{ marginTop: 8 }}>
              {formula}
            </p>
            <p className="helper-text" style={{ marginTop: 10 }}>
              A pontuação é calculada na apuração.
            </p>
          </div>

          {registro.observacoes && (
            <div className="section" style={{ marginBottom: 18 }}>
              <div className="section-title">Observações</div>
              <p className="helper-text">{registro.observacoes}</p>
            </div>
          )}

          <div className="section-title">Histórico do registro</div>
          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Usuário</th>
                  <th>Data/Hora</th>
                  <th>Valor anterior</th>
                  <th>Novo valor</th>
                  <th>Motivo</th>
                </tr>
              </thead>
              <tbody>
                {registro.historico.map((h) => (
                  <tr key={h.id}>
                    <td>{h.usuario}</td>
                    <td className="cell-muted">{h.dataHora}</td>
                    <td>{h.valorAnterior}</td>
                    <td>{h.novoValor}</td>
                    <td className="cell-muted">{h.motivo}</td>
                  </tr>
                ))}
                {registro.historico.length === 0 && (
                  <tr>
                    <td colSpan={5}>
                      <div className="empty-state">Nenhuma transição registrada.</div>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
        <div className="modal-footer">
          <button className="btn" type="button" onClick={onClose}>
            Fechar
          </button>
        </div>
      </div>
    </div>
  );
}
