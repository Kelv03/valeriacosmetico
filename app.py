from flask import Flask, request, jsonify
from flask_cors import CORS
from pymongo import MongoClient
from werkzeug.security import generate_password_hash, check_password_hash
from bson import ObjectId
import os

app = Flask(__name__)
# Configuração do CORS para permitir que seus arquivos HTML locais acessem o servidor
CORS(app, resources={r"/*": {"origins": "*"}}) 

# --- CONEXÃO MONGODB ---
MONGO_URI = "mongodb+srv://brenokelv_db_user:E3LBLBTpC8XNvzJB@cluster0.kjqtrat.mongodb.net/?appName=Cluster0"
client = MongoClient(MONGO_URI, tlsAllowInvalidCertificates=True)
db = client['valeriastore']

# Coleções
produtos_col = db['produtos']
admin_col = db['admin']
fretes_col = db['fretes']
vendedores_col = db['vendedores']

# --- SETUP INICIAL ---

# Cria o admin se não existir
if admin_col.count_documents({"usuario": "admin"}) == 0:
    admin_col.insert_one({
        "usuario": "admin", 
        "senha": generate_password_hash("valeria123")
    })
    print(">>> Admin padrão configurado.")

# Setup de fretes padrão
if fretes_col.count_documents({}) == 0:
    fretes_col.insert_many([
        {"cidade": "Retirar na Loja (Quitimbu)", "valor": 0.0},
        {"cidade": "Custódia - Centro", "valor": 10.0}
    ])

# --- ROTAS ---

@app.route('/login', methods=['POST'])
def login():
    dados = request.json
    usuario = dados.get('usuario', 'admin')
    senha = dados.get('senha')

    if not senha:
        return jsonify({"sucesso": False, "mensagem": "Senha obrigatória"}), 400

    if usuario == 'admin':
        admin = admin_col.find_one({"usuario": "admin"})
        if admin and check_password_hash(admin['senha'], senha):
            return jsonify({"sucesso": True, "tipo": "admin"}), 200
    else:
        vendedor = vendedores_col.find_one({"usuario": usuario})
        if vendedor and check_password_hash(vendedor['senha'], senha):
            return jsonify({"sucesso": True, "tipo": "vendedor"}), 200
            
    return jsonify({"sucesso": False, "mensagem": "Incorreto"}), 401

@app.route('/produtos', methods=['GET'])
def get_produtos():
    lista = []
    for p in produtos_col.find():
        p['_id'] = str(p['_id'])
        lista.append(p)
    return jsonify(lista)

@app.route('/produtos', methods=['POST'])
def add_produto():
    novo = request.json
    novo['estoque'] = int(novo.get('estoque', 0))
    # Calcula estoque se houver cores
    if novo.get('cores'):
        novo['estoque'] = sum(int(c.get('estoque', 0)) for c in novo['cores'])
    
    res = produtos_col.insert_one(novo)
    novo['_id'] = str(res.inserted_id)
    return jsonify(novo), 201

@app.route('/produtos/<id>', methods=['PUT'])
def update_produto(id):
    dados = request.json
    if 'cores' in dados and dados['cores']:
        dados['estoque'] = sum(int(c.get('estoque', 0)) for c in dados['cores'])
    elif 'estoque' in dados:
        dados['estoque'] = int(dados['estoque'])
        
    produtos_col.update_one({"_id": ObjectId(id)}, {"$set": dados})
    return jsonify({"sucesso": True})

@app.route('/produtos/<id>', methods=['DELETE'])
def delete_produto(id):
    produtos_col.delete_one({"_id": ObjectId(id)})
    return jsonify({"sucesso": True})

@app.route('/comprar', methods=['POST'])
def registrar_compra():
    carrinho = request.json.get('carrinho', [])
    for item in carrinho:
        p_id = item.get('id')
        qtd = int(item.get('quantidade', 1))
        cor_comprada = item.get('cor', '')
        
        produto = produtos_col.find_one({"_id": ObjectId(p_id)})
        if not produto: continue

        if cor_comprada and produto.get('cores'):
            for c in produto['cores']:
                if c['nome'] == cor_comprada:
                    if int(c.get('estoque', 0)) >= qtd:
                        c['estoque'] = int(c['estoque']) - qtd
                        novo_total = sum(int(x['estoque']) for x in produto['cores'])
                        produtos_col.update_one(
                            {"_id": ObjectId(p_id)}, 
                            {"$set": {"cores": produto['cores'], "estoque": novo_total}}
                        )
        else:
            if produto.get('estoque', 0) >= qtd:
                novo_est = produto['estoque'] - qtd
                produtos_col.update_one({"_id": ObjectId(p_id)}, {"$set": {"estoque": novo_est}})
            
    return jsonify({"sucesso": True}), 200

@app.route('/fretes', methods=['GET'])
def get_fretes():
    f = [dict(item, _id=str(item['_id'])) for item in fretes_col.find()]
    return jsonify(f)
@app.route('/config/admin', methods=['PUT'])
def atualizar_admin():
    dados = request.json
    novo_nome = dados.get('usuario')
    nova_senha = dados.get('senha')
    
    update_data = {}
    if novo_nome:
        update_data['usuario'] = novo_nome
    if nova_senha:
        update_data['senha'] = generate_password_hash(nova_senha)
        
    if update_data:
        # Atualiza o único registro de admin que existe
        admin_col.update_one({"usuario": {"$exists": True}}, {"$set": update_data})
        return jsonify({"sucesso": True, "mensagem": "Dados atualizados!"})
    
    return jsonify({"sucesso": False, "mensagem": "Nenhum dado enviado"}), 400
# --- EXECUÇÃO ---

if __name__ == '__main__':
    # debug=False e threaded=False resolvem o WinError 10038 no Windows 11
    app.run(host='0.0.0.0', port=5000, debug=False, threaded=False)