import os
import requests
import collections
import re
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv

# Carrega as variáveis de ambiente do arquivo .env
load_dotenv()

API_AUTH_URL = "https://sebratel.matrixdobrasil.ai/rest/v2/authuser"
API_DATA_URL = "https://sebratel.matrixdobrasil.ai/rest/v2/relAtAnalitico"
LOGIN = os.getenv("LOGIN")
CHAVE = os.getenv("CHAVE")

def obter_token_autenticacao() -> Optional[str]:
    """
    Realiza a autenticação na API e retorna o token de acesso (Bearer).
    
    Retorna:
        str: Token de acesso se a requisição for bem sucedida.
        None: Em caso de falha na autenticação ou erro de rede.
    """
    payload = {"login": LOGIN, "chave": CHAVE}
    headers = {"Content-Type": "application/json"}
    
    try:
        response = requests.post(API_AUTH_URL, json=payload, headers=headers, timeout=10)
        response.raise_for_status()
        dados = response.json()
        print("[INFO] Autenticação realizada com sucesso. Token obtido.")
        return dados.get("result", {}).get("token")
    except requests.exceptions.HTTPError as erro_http:
        print(f"[ERRO] Falha na autenticação HTTP: {erro_http}")
    except Exception as erro_geral:
        print(f"[ERRO] Erro inesperado ao obter token: {erro_geral}")
        
    return None

def calcular_janela_de_datas(dias: int = 5) -> tuple[str, str]:
    """
    Calcula a data inicial e final baseada na quantidade de dias atrás até o momento atual.
    
    Argumentos:
        dias (int): Quantidade de dias para retroagir. Padrão é 5 dias.
        
    Retorna:
        tuple: (data_inicial_formatada, data_final_formatada)
    """
    agora = datetime.now()
    data_passada = agora - timedelta(days=dias)
    
    data_inicial = data_passada.strftime("%Y-%m-%d 00:00:00")
    data_final = agora.strftime("%Y-%m-%d %H:%M:%S")
    return data_inicial, data_final

def extrair_dados_atendimentos(token: str, data_inicial: str, data_final: str) -> List[Dict[str, Any]]:
    """
    Consome a rota de analítico paginada e extrai todos os registros do período.
    Implementa limite de segurança e rate limit simples via timeouts.
    
    Argumentos:
        token (str): O Bearer token de autenticação.
        data_inicial (str): Data inicio no formato YYYY-MM-DD HH:MM:SS.
        data_final (str): Data fim no formato YYYY-MM-DD HH:MM:SS.
        
    Retorna:
        List[Dict]: Lista contendo todos os dicionários (linhas) da API.
    """
    headers = {
        "accept": "application/json",
        "Authorization": f"Bearer {token}"
    }

    pagina_atual = 1
    total_de_paginas = 1
    todas_as_linhas = []
    LIMITE_SEGURANCA_PAGINAS = 235 

    print(f"[INFO] Iniciando extração de dados ({data_inicial} até {data_final})...")

    while pagina_atual <= total_de_paginas and pagina_atual <= LIMITE_SEGURANCA_PAGINAS:
        params = {
            "data_inicial": data_inicial,
            "data_final": data_final,
            "page": pagina_atual,
            "limit": 100
        }
        
        try:
            resposta = requests.get(API_DATA_URL, headers=headers, params=params, timeout=15)
            resposta.raise_for_status()
            dados_resposta = resposta.json()
            
            if pagina_atual == 1:
                total_de_paginas = dados_resposta.get("total", 1)
                total_esperado = dados_resposta.get("records", 0)
                print(f"[INFO] Encontrados {total_esperado} registros distribuídos em {total_de_paginas} páginas.")
            
            linhas = dados_resposta.get("rows", [])
            todas_as_linhas.extend(linhas)
            print(f"[INFO] Página {pagina_atual}/{total_de_paginas} extraída com {len(linhas)} registros.")
            
            pagina_atual += 1
            
        except requests.exceptions.RequestException as e:
            print(f"[ERRO] Falha ao extrair a página {pagina_atual}: {e}")
            break
            
    return todas_as_linhas

def is_texto_valido(texto: Any) -> bool:
    """
    Verifica se o texto contém pelo menos 2 caracteres alfanuméricos
    e não é apenas uma sequência de dígitos ou "vazio".
    """
    if not texto: return False
    texto_str = str(texto).strip().lower()
    if texto_str in ["", "vazio", "null", "none"]: return False
    
    # Se contém apenas números, consideramos inválido para um "nome" de agente/contato
    if texto_str.isdigit(): return False
    
    # Se não tiver pelo menos 2 letras ou números, ignora (ex: ".", "-", "!")
    if len(re.findall(r'[a-zA-Z0-9]', texto_str)) < 2: return False
    
    return True

def validar_campo_texto(texto: Any, valor_padrao: str = "Não Informado") -> str:
    """
    Valida e higieniza campos de texto, convertendo nulos e literais 'Vazio'
    usando a nova lógica de validação.
    """
    if is_texto_valido(texto):
        return str(texto).strip()
    return valor_padrao

def sanitizar_dados(linhas: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Aplica as validações limpas e lógica de fallback em todos os registros.
    """
    linhas_sanitizadas = []
    for linha in linhas:
        linha_limpa = linha.copy()
        
        # --- Fallback: Agente ---
        # Se Agente não é válido -> Tenta Tipo de Atendimento
        agente = linha.get("agente")
        if not is_texto_valido(agente):
            agente = linha.get("tipo_atendimento")
            if not is_texto_valido(agente):
                agente = "Sistema/Automático"
        linha_limpa["agente"] = agente
        
        # --- Fallback: Contato (NOME) ---
        # Ordem de prioridade: Nome -> CPF -> Telefone -> Protocolo
        contato = linha.get("contato")
        if not is_texto_valido(contato):
            # Prioriza CPF como solicitado
            contato = linha.get("cpf") or linha.get("cpf_informado")
            if not is_texto_valido(contato):
                contato = linha.get("telefone")
                if not is_texto_valido(contato):
                    contato = f"Protocolo: {linha.get('protocolo', 'N/A')}"
        linha_limpa["contato"] = contato

        # --- Fallback: Serviço ---
        # Ordem: Serviço -> Conta -> Integração
        servico = linha.get("servico")
        if not is_texto_valido(servico):
            servico = linha.get("conta")
            if not is_texto_valido(servico):
                servico = linha.get("tipo_integracao", "Geral")
        linha_limpa["servico"] = servico

        # Outros campos simples
        linha_limpa["status"] = validar_campo_texto(linha.get("status"), "Finalizado")
        linha_limpa["tipo_integracao"] = validar_campo_texto(linha.get("tipo_integracao"), "Chat")
        
        # Conversão de tempo fallback
        tempo = linha.get("tempo_atendimento")
        linha_limpa["tempo_atendimento_segundos"] = 0 if not tempo or str(tempo).lower() == "vazio" else tempo
             
        linhas_sanitizadas.append(linha_limpa)
        
    return linhas_sanitizadas

def exibir_relatorio(linhas: List[Dict[str, Any]]) -> None:
    """
    Processa os dados sanitizados e exibe contadores e relatórios tabulares no terminal.
    """
    if not linhas:
        print("[AVISO] Nenhum dado para processar no relatório.")
        return

    contador_agentes = collections.Counter()
    contador_status = collections.Counter()
    contador_integracao = collections.Counter()
    
    # Acumulando dados processados
    for linha in linhas:
        contador_agentes[linha["agente"]] += 1
        contador_status[linha["status"]] += 1
        contador_integracao[linha["tipo_integracao"]] += 1
        
    print("\n" + "="*40)
    print("      RESUMO DOS ÚLTIMOS 5 DIAS")
    print("="*40)
    print(f"Total de Atendimentos Validados: {len(linhas)}\n")
    
    def imprimir_secao(titulo: str, contador: collections.Counter):
        print(f"--- {titulo} ---")
        for chave, quantidade in contador.most_common():
            print(f"- {chave:<22} | {quantidade:>4}")
        print()

    imprimir_secao("Top Agentes", contador_agentes)
    imprimir_secao("Volume por Status", contador_status)
    imprimir_secao("Canais de Integração", contador_integracao)
    print("="*40 + "\n")

def main():
    """
    Função orquestradora principal. Executa o fluxo sequencial da aplicação.
    """
    if not LOGIN or not CHAVE:
        print("[ERRO FATAL] Variáveis LOGIN ou CHAVE não encontradas no arquivo .env.")
        return
        
    token = obter_token_autenticacao()
    if token:
        data_inicio, data_fim = calcular_janela_de_datas(dias=5)
        linhas_brutas = extrair_dados_atendimentos(token, data_inicio, data_fim)
        
        if linhas_brutas:
            linhas_limpas = sanitizar_dados(linhas_brutas)
            exibir_relatorio(linhas_limpas)
        else:
            print("[AVISO] Não há registros para os últimos 5 dias.")

if __name__ == "__main__":
    main()
