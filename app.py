from flask import Flask, render_template, jsonify, request
from datetime import datetime, timedelta
import collections
import main as core_logic

app = Flask(__name__)

LIMITE_MAXIMO_DIAS = 7

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/dados')
def api_dados():
    data_inicial_str = request.args.get('data_inicial')
    data_final_str = request.args.get('data_final')

    # Validação: parâmetros obrigatórios
    if not data_inicial_str or not data_final_str:
        return jsonify({"erro": "Os parâmetros 'data_inicial' e 'data_final' são obrigatórios."}), 400

    try:
        data_inicial = datetime.strptime(data_inicial_str, "%Y-%m-%d")
        data_final = datetime.strptime(data_final_str, "%Y-%m-%d")
    except ValueError:
        return jsonify({"erro": "Formato de data inválido. Use YYYY-MM-DD."}), 400

    # Validação: data final não pode ser antes da data inicial
    if data_final < data_inicial:
        return jsonify({"erro": "A data final não pode ser anterior à data inicial."}), 400

    # Validação: limite máximo de 7 dias
    delta = (data_final - data_inicial).days
    if delta > LIMITE_MAXIMO_DIAS:
        return jsonify({"erro": f"O intervalo máximo permitido é de {LIMITE_MAXIMO_DIAS} dias. Você selecionou {delta} dias."}), 400

    # Formata para o padrão da API
    data_inicial_fmt = data_inicial.strftime("%Y-%m-%d 00:00:00")
    data_final_fmt = data_final.strftime("%Y-%m-%d 23:59:59")

    token = core_logic.obter_token_autenticacao()
    if not token:
        return jsonify({"erro": "Falha na autenticação da API."}), 500

    linhas_brutas = core_logic.extrair_dados_atendimentos(token, data_inicial_fmt, data_final_fmt)

    if not linhas_brutas:
        return jsonify({"erro": "Nenhum dado encontrado para o período selecionado."}), 404

    linhas_limpas = core_logic.sanitizar_dados(linhas_brutas)

    contador_agentes = collections.Counter()
    contador_status = collections.Counter()
    contador_integracao = collections.Counter()
    contador_servicos = collections.Counter()
    contador_humores = collections.Counter()
    contador_contas = collections.Counter()
    contador_tipos = collections.Counter()
    contador_contatos = collections.Counter()

    for linha in linhas_limpas:
        contador_agentes[linha["agente"]] += 1
        contador_status[linha["status"]] += 1
        contador_integracao[linha["tipo_integracao"]] += 1
        contador_servicos[linha.get("servico", "Não Informado")] += 1
        contador_humores[linha.get("humor", "Não Informado")] += 1
        contador_contas[linha.get("conta", "Não Informado")] += 1
        contador_tipos[linha.get("tipo_atendimento", "Não Informado")] += 1
        contador_contatos[linha.get("contato", "Não Informado")] += 1

    dados_front = {
        "top_agentes": [{"nome": k, "quantidade": v} for k, v in contador_agentes.most_common()],
        "status": [{"nome": k, "quantidade": v} for k, v in contador_status.most_common()],
        "integracoes": [{"nome": k, "quantidade": v} for k, v in contador_integracao.most_common()],
        "servicos": [{"nome": k, "quantidade": v} for k, v in contador_servicos.most_common()],
        "humores": [{"nome": k, "quantidade": v} for k, v in contador_humores.most_common()],
        "contas": [{"nome": k, "quantidade": v} for k, v in contador_contas.most_common()],
        "tipos": [{"nome": k, "quantidade": v} for k, v in contador_tipos.most_common()],
        "contatos": [{"nome": k, "quantidade": v} for k, v in contador_contatos.most_common(20)], # Top 20 contatos
        "raw_data": linhas_limpas, # Todos os dados para a tabela detalhada
        "total": len(linhas_limpas),
        "periodo": f"{data_inicial_str} a {data_final_str}"
    }

    return jsonify(dados_front)

if __name__ == '__main__':
    app.run(debug=True, port=5000)
