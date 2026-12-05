
import type { UsuarioAutenticado } from '../services/api';

const PERMISSOES_ROTAS: Record<string, string> = {
  '/preenchimento': 'acesso.registrar_resultado',
  '/validacao': 'acesso.homologar_resultado',
  '/fechamento': 'acesso.encerrar_ciclo',
  '/configuracao-indicadores': 'acesso.cadastrar_indicador',
  '/auditoria': 'acesso.consultar_auditoria',
  '/minha-pontuacao': 'acesso.consultar_propria_pontuacao',
  '/analise-recursos': 'acesso.julgar_recurso',
  '/envio-folha': 'acesso.enviar_resultado_folha',
};

const PERMISSOES_EXPORTAR = [
  'acesso.registrar_resultado',
  'acesso.homologar_resultado',
  'acesso.publicar_resultado',
];

const PERMISSOES_CADASTRO = ['acesso.cadastrar_unidade', 'acesso.cadastrar_avaliado'];

const ROTAS_PUBLICAS_PARA_AUTENTICADOS = new Set([
  '/dashboard',
  '/indicadores',
]);

export function podeAcessarRota(
  usuario: UsuarioAutenticado | null,
  rota: string,
): boolean {
  if (!usuario) return false;
  
  if (usuario.is_superuser) return true;

  if (ROTAS_PUBLICAS_PARA_AUTENTICADOS.has(rota)) {
    return true;
  }

  if (rota === '/usuarios-permissoes') {
    return PERMISSOES_CADASTRO.some((permissao) => usuario.permissoes.includes(permissao));
  }

  const permissao = PERMISSOES_ROTAS[rota];

  if (!permissao) return false;

  return usuario.permissoes.includes(permissao);
}

export function podeApresentarRecurso(usuario: UsuarioAutenticado | null): boolean {
  if (!usuario) return false;
  if (usuario.is_superuser) return true;
  return usuario.permissoes.includes('acesso.apresentar_recurso');
}

export function podeExportarResultados(usuario: UsuarioAutenticado | null): boolean {
  if (!usuario) return false;
  if (usuario.is_superuser) return true;
  return PERMISSOES_EXPORTAR.some((permissao) => usuario.permissoes.includes(permissao));
}
