// Cliente da API do backend (backend/, Django).
// O Vite encaminha /api para http://127.0.0.1:8000 (ver vite.config.ts).
// Enquanto não há login real, o perfil escolhido no Header vai no cabeçalho X-Perfil.

import type {
  AuditoriaEntrada,
  Distrito,
  PerfilId,
  RegistroIndicador,
  StatusCadastro,
  Unidade,
  Usuario,
} from '../types';
import type {
  Normativa,
  CompetenciaNormativa,
  IndicadorNormativa,
  RegraCalculo,
  DadosRegraCalculo,
  DadosNormativa,
  DadosCompetencia,
  DadosIndicador,
  DadosAtualizacaoIndicador,
} from '../types/normativa';

const BASE = '/api';

// interface Identidade {
//   perfil: PerfilId;
//   usuario: string;
// }

// let identidade: Identidade | null = null;

// export function definirIdentidade(nova: Identidade) {
//   identidade = nova;
// }

export type ErrosCampos = Record<string, string[]>;

export class ErroApi extends Error {
  status: number;
  campos: ErrosCampos;

  constructor(status: number, campos: ErrosCampos) {
    super(Object.values(campos).flat().join(' ') || `Erro ${status} na API`);
    this.status = status;
    this.campos = campos;
  }
}

function normalizarErros(corpo: unknown): ErrosCampos {
  if (corpo && typeof corpo === 'object') {
    return Object.fromEntries(
      Object.entries(corpo as Record<string, unknown>).map(([campo, msg]) => [
        campo,
        Array.isArray(msg) ? msg.map(String) : [String(msg)],
      ]),
    );
  }
  return { detail: ['Não foi possível falar com o servidor.'] };
}

// async function requisicao<T>(caminho: string, opcoes: RequestInit = {}): Promise<T> {
//   const headers: Record<string, string> = { 'Content-Type': 'application/json' };
//   if (identidade) {
//     headers['X-Perfil'] = identidade.perfil;
//     // Cabeçalho HTTP não aceita acentos: vai codificado e o backend decodifica.
//     headers['X-Usuario'] = encodeURIComponent(identidade.usuario);
//   }

//   const resposta = await fetch(`${BASE}${caminho}`, { ...opcoes, headers });
//   const texto = await resposta.text();
//   let corpo: unknown = null;
//   try {
//     corpo = texto ? JSON.parse(texto) : null;
//   } catch {
//     throw new ErroApi(resposta.status || 503, { detail: ['Backend indisponível.'] });
//   }
//   if (!resposta.ok) throw new ErroApi(resposta.status, normalizarErros(corpo));
//   return corpo as T;
// }


let csrfToken: string | null = null;

async function prepararCsrf(): Promise<string> {
  const resposta = await fetch('/api/auth/csrf/', {
    credentials: 'same-origin',
  });

  if (!resposta.ok) {
    throw new Error('Não foi possível preparar a autenticação.');
  }

  const dados = await resposta.json();
  csrfToken = dados.csrfToken;
  return csrfToken!;
}

async function requisicao<T>(
  caminho: string,
  opcoes: RequestInit = {},
): Promise<T> {
  const metodo = (opcoes.method ?? 'GET').toUpperCase();
  const precisaCsrf = !['GET', 'HEAD', 'OPTIONS', 'TRACE'].includes(metodo);

  if (precisaCsrf) {
    await prepararCsrf();
  }

  const headers = new Headers(opcoes.headers);

  if (opcoes.body != null && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  if (precisaCsrf && csrfToken) {
    headers.set('X-CSRFToken', csrfToken);
  }

  const resposta = await fetch(`${BASE}${caminho}`, {
    ...opcoes,
    credentials: 'same-origin',
    headers,
  });

  const texto = await resposta.text();
  let corpo: unknown = null;

  try {
    corpo = texto ? JSON.parse(texto) : null;
  } catch {
    throw new ErroApi(resposta.status || 503, {
      detail: ['Resposta inválida do servidor.'],
    });
  }

  if (!resposta.ok) {
    throw new ErroApi(resposta.status, normalizarErros(corpo));
  }

  return corpo as T;
}

function nomeDoArquivo(resposta: Response, reserva: string) {
  const disposicao = resposta.headers.get('Content-Disposition') ?? '';
  const encontrado = /filename="([^"]+)"/.exec(disposicao);
  return encontrado?.[1] || reserva;
}

async function baixarCsv(caminho: string, nomeReserva: string): Promise<void> {
  const resposta = await fetch(`${BASE}${caminho}`, { credentials: 'same-origin' });
  if (!resposta.ok) {
    const texto = await resposta.text();
    let corpo: unknown = null;
    try {
      corpo = texto ? JSON.parse(texto) : null;
    } catch {
      corpo = null;
    }
    throw new ErroApi(resposta.status, normalizarErros(corpo));
  }
  const blob = await resposta.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = nomeDoArquivo(resposta, nomeReserva);
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

async function baixarCsvPost(caminho: string, corpo: unknown, nomeReserva: string): Promise<void> {
  await prepararCsrf();
  const headers = new Headers({ 'Content-Type': 'application/json' });
  if (csrfToken) headers.set('X-CSRFToken', csrfToken);
  const resposta = await fetch(`${BASE}${caminho}`, {
    method: 'POST',
    credentials: 'same-origin',
    headers,
    body: JSON.stringify(corpo),
  });
  if (!resposta.ok) {
    const texto = await resposta.text();
    let dados: unknown = null;
    try {
      dados = texto ? JSON.parse(texto) : null;
    } catch {
      dados = null;
    }
    throw new ErroApi(resposta.status, normalizarErros(dados));
  }
  const blob = await resposta.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = nomeDoArquivo(resposta, nomeReserva);
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}


// A API devolve null em campos vazios; os tipos do front usam campos opcionais.
function semNulos<T extends object>(obj: T): T {
  return Object.fromEntries(Object.entries(obj).filter(([, v]) => v !== null)) as T;
}

export interface DadosUnidade {
  nome: string;
  distritoId: string;
  tipo: string;
  cnes?: string;
}

export interface DadosUsuario {
  nome: string;
  email: string;
  matricula?: string;
  perfilId: PerfilId;
  unidadeId: string | null;
  distritoId: string | null;
}

const json = (dados: unknown) => JSON.stringify(dados);


export interface UsuarioAutenticado {
  id: number;
  username: string;
  nome: string;
  grupos: string[];
  permissoes: string[];
  is_staff: boolean;
  is_superuser: boolean;
}

export interface RespostaAutenticacao {
  usuario: UsuarioAutenticado;
}


export const api = {
  login: (username: string, password: string) =>
    requisicao<RespostaAutenticacao>('/auth/login/', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),

  usuarioAutenticado: () =>
    requisicao<RespostaAutenticacao>('/auth/me/'),

  logout: async () => {
    await prepararCsrf();
    await requisicao<{ message: string }>('/auth/logout/', {
      method: 'POST',
    });
    csrfToken = null;
  },

  listarDistritos: () => requisicao<Distrito[]>('/distritos/'),
  listarUnidades: () => requisicao<Unidade[]>('/unidades/').then((l) => l.map(semNulos)),
  listarUsuarios: () => requisicao<Usuario[]>('/usuarios/').then((l) => l.map(semNulos)),
  listarAuditoria: () => requisicao<AuditoriaEntrada[]>('/auditoria/'),

  criarUnidade: (dados: DadosUnidade) =>
    requisicao<Unidade>('/unidades/', { method: 'POST', body: json(dados) }).then(semNulos),
  atualizarUnidade: (id: string, dados: Partial<DadosUnidade>) =>
    requisicao<Unidade>(`/unidades/${id}/`, { method: 'PATCH', body: json(dados) }).then(semNulos),
  alterarStatusUnidade: (id: string, status: StatusCadastro) =>
    requisicao<Unidade>(`/unidades/${id}/${status === 'Ativo' ? 'reativar' : 'inativar'}/`, {
      method: 'POST',
    }).then(semNulos),

  criarUsuario: (dados: DadosUsuario) =>
    requisicao<Usuario>('/usuarios/', { method: 'POST', body: json(dados) }).then(semNulos),
  atualizarUsuario: (id: string, dados: Partial<DadosUsuario>) =>
    requisicao<Usuario>(`/usuarios/${id}/`, { method: 'PATCH', body: json(dados) }).then(semNulos),
  alterarStatusUsuario: (id: string, status: StatusCadastro) =>
    requisicao<Usuario>(`/usuarios/${id}/${status === 'Ativo' ? 'reativar' : 'inativar'}/`, {
      method: 'POST',
    }).then(semNulos),

  // ==========================================
  // Normativa e Indicadores
  // ==========================================

  listarNormativas: () =>
    requisicao<Normativa[]>('/normativa/normativas/'),


  cadastrarNormativa(dados: DadosNormativa) {
    return requisicao<Normativa>(
      '/normativa/normativas/',
      {
        method: 'POST',
        body: JSON.stringify(dados),
      },
    );
  },

  cadastrarCompetencia(dados: DadosCompetencia) {
    return requisicao<CompetenciaNormativa>(
      '/normativa/competencias/',
      {
        method: 'POST',
        body: JSON.stringify(dados),
      },
    );
  },


  listarCompetenciasNormativa: () =>
    requisicao<CompetenciaNormativa[]>(
      '/normativa/competencias/'
    ),

  listarIndicadoresNormativa: (normativaId?: number) =>
    requisicao<IndicadorNormativa[]>(
      '/normativa/indicadores/' +
      (normativaId !== undefined
        ? `?normativa=${normativaId}`
        : '')
    ),

  cadastrarIndicador(dados: DadosIndicador) {
  return requisicao<IndicadorNormativa>(
    '/normativa/indicadores/',
    {
      method: 'POST',
      body: json(dados),
    },
  );
},

  atualizarIndicador(
    id: number,
    dados: DadosAtualizacaoIndicador,
  ) {
    return requisicao<IndicadorNormativa>(
      `/normativa/indicadores/${id}/`,
      {
        method: 'PUT',
        body: json(dados),
      },
    );
  },

  listarRegrasCalculo: (indicadorId?: number) =>
    requisicao<RegraCalculo[]>(
      '/normativa/regras/' +
      (indicadorId !== undefined
        ? `?indicador=${indicadorId}`
        : '')
    ),

  configurarRegraCalculo(dados: DadosRegraCalculo) {
    return requisicao<RegraCalculo>(
      '/normativa/regras/',
      {
        method: 'POST',
        body: json(dados),
      },
    );
  },

  listarCiclos: () => requisicao<ListaCiclos>('/apuracao/ciclos/'),

  calcularCiclo: (identificador: string) =>
    requisicao<ResultadosApuracao>(`/apuracao/ciclos/${identificador}/calcular/`, {
      method: 'POST',
    }),

  homologarCiclo: (identificador: string, confirmarZerados: boolean) =>
    requisicao<ResultadosApuracao>(`/apuracao/ciclos/${identificador}/homologar/`, {
      method: 'POST',
      body: json({ confirmar_zerados: confirmarZerados }),
    }),

  listarResultados: (ano: number, mes: number) =>
    requisicao<ResultadosApuracao>(`/apuracao/resultados/?ano=${ano}&mes=${mes}`),

  resumoApuracao: (ano: number, mes: number) =>
    requisicao<ResumoApuracao>(`/apuracao/resumo/?ano=${ano}&mes=${mes}`),

  abrirCiclo: (ano: number, mes: number) =>
    requisicao<CicloApuracao>('/apuracao/ciclos/', {
      method: 'POST',
      body: json({ ano, mes }),
    }),

  encerrarCiclo: (identificador: string) =>
    requisicao<CicloApuracao>(`/apuracao/ciclos/${identificador}/encerrar/`, {
      method: 'POST',
    }),

  listarRegistros: (filtro: { ano: number; mes: number; status?: string; avaliado?: string }) => {
    const params = new URLSearchParams({
      ano: String(filtro.ano),
      mes: String(filtro.mes),
    });
    if (filtro.status) params.set('status', filtro.status);
    if (filtro.avaliado) params.set('avaliado', filtro.avaliado);
    return requisicao<RegistroIndicador[]>(`/coleta/registros/?${params}`);
  },

  salvarRegistro: (id: string, dados: { valor: number; observacoes?: string }) =>
    requisicao<RegistroIndicador>(`/coleta/registros/${id}/`, {
      method: 'PATCH',
      body: json(dados),
    }),

  enviarRegistros: (dados: { ano: number; mes: number; ids?: string[]; avaliado?: string }) =>
    requisicao<RegistroIndicador[]>('/coleta/registros/enviar/', {
      method: 'POST',
      body: json(dados),
    }),

  listarIndicadoresParaColeta: (filtro: { ano: number; mes: number; tipoUnidade?: string }) => {
    const params = new URLSearchParams({
      ano: String(filtro.ano),
      mes: String(filtro.mes),
    });
    if (filtro.tipoUnidade) params.set('tipo_unidade', filtro.tipoUnidade);
    return requisicao<IndicadorParaColeta[]>(`/normativa/coleta/indicadores/?${params}`);
  },

  listarCompetenciasPublicadas: () =>
    requisicao<CompetenciaPublicada[]>('/publicacao/competencias/'),

  minhaPontuacao: (ano: number, mes: number) =>
    requisicao<MinhaPontuacao>(`/publicacao/minha-pontuacao/?ano=${ano}&mes=${mes}`),

  exportarResultados: (ano: number, mes: number) =>
    baixarCsv(
      `/publicacao/exportar/?ano=${ano}&mes=${mes}`,
      `resultados-${ano}-${String(mes).padStart(2, '0')}.csv`,
    ),

  listarRecursos: (filtro: { ano: number; mes: number; status?: string }) => {
    const params = new URLSearchParams({
      ano: String(filtro.ano),
      mes: String(filtro.mes),
    });
    if (filtro.status) params.set('status', filtro.status);
    return requisicao<Recurso[]>(`/recurso/recursos/?${params}`);
  },

  apresentarRecurso: (dados: {
    ano: number;
    mes: number;
    indicador_codigo?: string;
    indicador_id?: number;
    motivo: string;
  }) =>
    requisicao<Recurso>('/recurso/recursos/', {
      method: 'POST',
      body: json(dados),
    }),

  julgarRecurso: (
    id: number,
    dados: { decisao: 'deferido' | 'indeferido'; justificativa: string; valor_corrigido?: string },
  ) =>
    requisicao<Recurso>(`/recurso/recursos/${id}/julgar/`, {
      method: 'POST',
      body: json(dados),
    }),

  listarRemessas: (ano: number, mes: number) =>
    requisicao<RemessaFolha[]>(`/pagamento/remessas/?ano=${ano}&mes=${mes}`),

  gerarRemessa: (ano: number, mes: number) =>
    baixarCsvPost(
      '/pagamento/remessas/',
      { ano, mes },
      `remessa-${ano}-${String(mes).padStart(2, '0')}.csv`,
    ),
};

export interface CicloApuracao {
  identificador: string;
  ano: number;
  mes: number;
  label: string;
  status: 'aberto' | 'encerrado';
  aberto_em: string;
  encerrado_em: string | null;
}

export interface ListaCiclos {
  progresso: { aberto: number; encerrado: number };
  ciclos: CicloApuracao[];
}

export interface PendenciaZerada {
  avaliado_id: string;
  avaliado_nome: string;
  indicador_id: number;
  indicador_codigo: string;
  indicador_nome: string;
  motivo: string;
}

export interface IndicadorApurado {
  indicador_id: number;
  indicador_codigo: string;
  indicador_nome: string;
  nivel: string;
  forma_calculo: string;
  valor: string | null;
  meta: string | null;
  peso_vigente: string;
  nota: string | null;
  pontos: string | null;
  regra: string;
  pendente_zerar: boolean;
  zerado: boolean;
  motivo: string;
}

export interface ResultadoAvaliadoApi {
  avaliado_id: string;
  avaliado_nome: string;
  unidade_id: string;
  distrito_id: string;
  nota: string;
  indicadores: IndicadorApurado[];
}

export interface ResultadosApuracao {
  ano: number;
  mes: number;
  situacao: 'nao_calculada' | 'calculada' | 'publicada';
  publicada: boolean;
  avaliados: ResultadoAvaliadoApi[];
  pendencias: PendenciaZerada[];
}

export interface NotaTerritorial {
  nota: string;
  quantidade: number;
}

export interface ResumoApuracao {
  ano: number;
  mes: number;
  situacao: 'nao_calculada' | 'calculada' | 'publicada';
  publicada: boolean;
  unidades: (NotaTerritorial & { unidade_id: string; distrito_id: string })[];
  distritos: (NotaTerritorial & { distrito_id: string })[];
}

export interface CompetenciaPublicada {
  ano: number;
  mes: number;
  label: string;
  publicada_em: string | null;
}

export interface IndicadorPublicado {
  indicador_codigo: string;
  indicador_nome: string;
  forma_calculo: string;
  regra: string;
  valor: string | null;
  meta: string | null;
  peso: string | null;
  pontos: string | null;
}

export interface MinhaPontuacao {
  ano: number;
  mes: number;
  avaliado_id: string;
  avaliado_nome: string;
  nota: string;
  unidade_id: string;
  distrito_id: string;
  nota_unidade: string | null;
  nota_distrito: string | null;
  indicadores: IndicadorPublicado[];
}

export interface Recurso {
  id: number;
  ano: number;
  mes: number;
  avaliado_id: string;
  avaliado_nome: string;
  indicador_id: number;
  indicador_codigo: string;
  indicador_nome: string;
  motivo: string;
  status: 'aberto' | 'deferido' | 'indeferido';
  valor_original: string | null;
  valor_corrigido: string | null;
  justificativa: string;
  apresentado_em: string;
  julgado_em: string | null;
}

export interface RemessaFolha {
  id: number;
  ano: number;
  mes: number;
  gerada_em: string;
  usuario_id: number;
  usuario_nome: string;
  quantidade_linhas: number;
  quantidade_fora: number;
  arquivo: string;
}

export interface IndicadorParaColeta {
  codigo: string;
  nome: string;
  formula: string;
  unidade_medida: string;
  meta: string | null;
  forma_calculo: string;
  pai_codigo: string;
  nivel: string;
}
