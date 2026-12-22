import os
import re
import uuid
from datetime import date, datetime
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.datastructures import MultiDict
from werkzeug.security import generate_password_hash, check_password_hash

from config import conectar

app = Flask(__name__)
app.secret_key = "troque-esta-frase-por-algo-longo-e-secreto-123"

# Configurações de upload de imagem
app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "static", "uploads")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # limite de 5 MB
EXTENSOES_PERMITIDAS = {"png", "jpg", "jpeg", "webp"}

# Critério para um evento ser considerado "destaque"
# (para testar com poucas contas, deixe o mínimo em 1; antes da apresentação, suba para 2 ou 3)
DESTAQUE_MEDIA_MINIMA = 4.0
DESTAQUE_MIN_AVALIACOES = 1

# Tipos de organizador que aparecem no cadastro, no perfil e nos filtros do mural
TIPOS_ORGANIZADOR = [
    "Feirante",
    "Produtor local",
    "ONG",
    "Coletivo cultural",
    "Artista independente",
    "Outro",
]


@app.context_processor
def injetar_destaque():
    """Deixa os critérios de destaque disponíveis em todos os templates."""
    return {
        "destaque_media": DESTAQUE_MEDIA_MINIMA,
        "destaque_min": DESTAQUE_MIN_AVALIACOES,
        "tipos_organizador": TIPOS_ORGANIZADOR,
    }


# ---------- Proteção de páginas ----------
def organizador_required(funcao):
    """Só deixa entrar quem está logado como organizador."""
    @wraps(funcao)
    def protegida(*args, **kwargs):
        if "usuario_id" not in session:
            flash("Faça login para continuar.", "erro")
            return redirect(url_for("login"))
        if session.get("usuario_tipo") != "organizador":
            flash("Esta área é exclusiva para contas de organizador.", "erro")
            return redirect(url_for("inicio"))
        return funcao(*args, **kwargs)
    return protegida


# ---------- Páginas gerais ----------
@app.route("/")
def inicio():
    return render_template("index.html")


# ---------- Cadastro, login e logout ----------
@app.route("/cadastro", methods=["GET", "POST"])
def cadastro():
    if request.method == "POST":
        nome = request.form["nome"].strip()
        email = request.form["email"].strip().lower()
        senha = request.form["senha"]
        tipo = request.form["tipo"]
        tipo_organizador = request.form.get("tipo_organizador", "").strip()
        sobre = request.form.get("sobre", "").strip()

        if tipo not in ("comum", "organizador"):
            tipo = "comum"

        if tipo == "organizador":
            if tipo_organizador not in TIPOS_ORGANIZADOR:
                tipo_organizador = "Outro"
            sobre = sobre[:1000]
        else:
            tipo_organizador = ""
            sobre = ""

        if not nome or not email or len(senha) < 6:
            flash("Preencha todos os campos. A senha precisa ter pelo menos 6 caracteres.", "erro")
            return render_template("cadastro.html")

        conexao = conectar()
        try:
            with conexao.cursor() as cursor:
                cursor.execute("SELECT id FROM usuarios WHERE email = %s", (email,))
                if cursor.fetchone():
                    flash("Este e-mail já está cadastrado.", "erro")
                    return render_template("cadastro.html")

                cursor.execute(
                    """INSERT INTO usuarios (nome, email, senha, tipo, tipo_organizador, sobre)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (nome, email, generate_password_hash(senha), tipo,
                     tipo_organizador or None, sobre or None),
                )
            conexao.commit()
        finally:
            conexao.close()

        flash("Cadastro realizado! Agora faça seu login.", "sucesso")
        return redirect(url_for("login"))

    return render_template("cadastro.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        senha = request.form["senha"]

        conexao = conectar()
        try:
            with conexao.cursor() as cursor:
                cursor.execute(
                    "SELECT id, nome, senha, tipo FROM usuarios WHERE email = %s", (email,)
                )
                usuario = cursor.fetchone()
        finally:
            conexao.close()

        if usuario and check_password_hash(usuario["senha"], senha):
            session["usuario_id"] = usuario["id"]
            session["usuario_nome"] = usuario["nome"]
            session["usuario_tipo"] = usuario["tipo"]
            flash("Bem-vindo(a), " + usuario["nome"] + "!", "sucesso")
            return redirect(url_for("inicio"))

        flash("E-mail ou senha incorretos.", "erro")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Você saiu da sua conta.", "sucesso")
    return redirect(url_for("inicio"))


# ---------- Lista de eventos (com filtros) ----------
@app.route("/eventos")
def eventos():
    # --- lê os filtros que vieram pela URL ---
    busca = request.args.get("busca", "").strip()
    id_categoria = request.args.get("categoria", "")
    so_gratuitos = request.args.get("gratuito") == "1"
    ids_acessibilidade = request.args.getlist("acessibilidades")

    # --- monta as condições só com o que foi escolhido ---
    condicoes = ["e.data_evento >= CURDATE()"]
    parametros = []

    if busca:
        condicoes.append("(e.titulo LIKE %s OR e.descricao LIKE %s OR e.bairro LIKE %s)")
        termo = "%" + busca + "%"
        parametros += [termo, termo, termo]

    if id_categoria.isdigit():
        condicoes.append("e.id_categoria = %s")
        parametros.append(int(id_categoria))

    if so_gratuitos:
        condicoes.append("e.gratuito = 1")

    for id_acess in ids_acessibilidade:
        if id_acess.isdigit():
            condicoes.append(
                "EXISTS (SELECT 1 FROM evento_acessibilidade x "
                "WHERE x.id_evento = e.id AND x.id_acessibilidade = %s)"
            )
            parametros.append(int(id_acess))

    sql = """
        SELECT e.id, e.titulo, e.descricao, e.endereco, e.bairro,
               e.gratuito, e.preco, e.imagem,
               DATE_FORMAT(e.data_evento, '%%d/%%m/%%Y') AS data_br,
               TIME_FORMAT(e.horario, '%%H:%%i') AS hora,
               c.nome AS categoria,
               u.nome AS organizador,
               GROUP_CONCAT(a.nome SEPARATOR ', ') AS acessibilidades,
               (SELECT ROUND(AVG(nota), 1) FROM avaliacoes WHERE id_evento = e.id) AS media,
               (SELECT COUNT(*) FROM avaliacoes WHERE id_evento = e.id) AS total_avaliacoes
        FROM eventos e
        JOIN categorias c ON c.id = e.id_categoria
        JOIN usuarios u ON u.id = e.id_organizador
        LEFT JOIN evento_acessibilidade ea ON ea.id_evento = e.id
        LEFT JOIN acessibilidades a ON a.id = ea.id_acessibilidade
        WHERE """ + " AND ".join(condicoes) + """
        GROUP BY e.id
        ORDER BY e.data_evento, e.horario
    """

    conexao = conectar()
    try:
        with conexao.cursor() as cursor:
            cursor.execute(sql, parametros)
            lista = cursor.fetchall()

            cursor.execute("SELECT id, nome FROM categorias ORDER BY nome")
            categorias = cursor.fetchall()
            cursor.execute("SELECT id, nome FROM acessibilidades ORDER BY nome")
            acessibilidades = cursor.fetchall()
    finally:
        conexao.close()

    filtros_ativos = bool(busca or id_categoria.isdigit() or so_gratuitos or ids_acessibilidade)

    return render_template(
        "eventos.html",
        eventos=lista,
        categorias=categorias,
        acessibilidades=acessibilidades,
        busca=busca,
        id_categoria=id_categoria,
        so_gratuitos=so_gratuitos,
        ids_acessibilidade=ids_acessibilidade,
        filtros_ativos=filtros_ativos,
    )


# ---------- Mural do organizador local ----------
@app.route("/mural")
def mural():
    filtro_tipo = request.args.get("tipo", "")

    condicoes = ["u.tipo = 'organizador'"]
    parametros = []
    if filtro_tipo in TIPOS_ORGANIZADOR:
        condicoes.append("u.tipo_organizador = %s")
        parametros.append(filtro_tipo)

    sql = """
        SELECT u.id, u.nome, u.tipo_organizador, u.sobre,
               COUNT(DISTINCT CASE WHEN e.data_evento >= CURDATE() THEN e.id END) AS eventos_futuros,
               ROUND(AVG(av.nota), 1) AS media
        FROM usuarios u
        LEFT JOIN eventos e ON e.id_organizador = u.id
        LEFT JOIN avaliacoes av ON av.id_evento = e.id
        WHERE """ + " AND ".join(condicoes) + """
        GROUP BY u.id
        ORDER BY eventos_futuros DESC, u.nome
    """

    conexao = conectar()
    try:
        with conexao.cursor() as cursor:
            cursor.execute(sql, parametros)
            organizadores = cursor.fetchall()
    finally:
        conexao.close()

    return render_template(
        "mural.html",
        organizadores=organizadores,
        filtro_tipo=filtro_tipo if filtro_tipo in TIPOS_ORGANIZADOR else "",
    )


@app.route("/organizador/<int:id_organizador>")
def organizador(id_organizador):
    conexao = conectar()
    try:
        with conexao.cursor() as cursor:
            cursor.execute("""
                SELECT id, nome, tipo_organizador, sobre,
                       DATE_FORMAT(criado_em, '%%m/%%Y') AS desde
                FROM usuarios
                WHERE id = %s AND tipo = 'organizador'
            """, (id_organizador,))
            org = cursor.fetchone()
            if not org:
                abort(404)

            cursor.execute("""
                SELECT e.id, e.titulo, e.endereco, e.bairro,
                       e.gratuito, e.preco, e.imagem,
                       DATE_FORMAT(e.data_evento, '%%d/%%m/%%Y') AS data_br,
                       TIME_FORMAT(e.horario, '%%H:%%i') AS hora,
                       c.nome AS categoria,
                       (SELECT ROUND(AVG(nota), 1) FROM avaliacoes WHERE id_evento = e.id) AS media,
                       (SELECT COUNT(*) FROM avaliacoes WHERE id_evento = e.id) AS total_avaliacoes
                FROM eventos e
                JOIN categorias c ON c.id = e.id_categoria
                WHERE e.id_organizador = %s AND e.data_evento >= CURDATE()
                ORDER BY e.data_evento, e.horario
            """, (id_organizador,))
            proximos = cursor.fetchall()

            cursor.execute(
                "SELECT COUNT(*) AS total FROM eventos WHERE id_organizador = %s AND data_evento < CURDATE()",
                (id_organizador,),
            )
            realizados = cursor.fetchone()["total"]
    finally:
        conexao.close()

    return render_template("organizador.html", org=org, proximos=proximos, realizados=realizados)


@app.route("/perfil", methods=["GET", "POST"])
@organizador_required
def perfil():
    conexao = conectar()
    try:
        with conexao.cursor() as cursor:
            cursor.execute(
                "SELECT nome, tipo_organizador, sobre FROM usuarios WHERE id = %s",
                (session["usuario_id"],),
            )
            dados = cursor.fetchone()

            if request.method == "POST":
                tipo_org = request.form.get("tipo_organizador", "").strip()
                sobre = request.form.get("sobre", "").strip()

                if tipo_org not in TIPOS_ORGANIZADOR:
                    flash("Escolha o tipo de organizador.", "erro")
                elif len(sobre) > 1000:
                    flash("A apresentação pode ter no máximo 1000 caracteres.", "erro")
                else:
                    cursor.execute(
                        "UPDATE usuarios SET tipo_organizador = %s, sobre = %s WHERE id = %s",
                        (tipo_org, sobre or None, session["usuario_id"]),
                    )
                    conexao.commit()
                    flash("Perfil atualizado!", "sucesso")
                    return redirect(url_for("organizador", id_organizador=session["usuario_id"]))

                # se deu erro, mantém o que a pessoa digitou
                dados = {"nome": dados["nome"], "tipo_organizador": tipo_org, "sobre": sobre}
    finally:
        conexao.close()

    return render_template("perfil.html", dados=dados)


# ---------- Destaques (eventos mais bem avaliados) ----------
@app.route("/destaques")
def destaques():
    conexao = conectar()
    try:
        with conexao.cursor() as cursor:
            cursor.execute("""
                SELECT e.id, e.titulo, e.endereco, e.bairro,
                       e.gratuito, e.preco, e.imagem,
                       DATE_FORMAT(e.data_evento, '%%d/%%m/%%Y') AS data_br,
                       TIME_FORMAT(e.horario, '%%H:%%i') AS hora,
                       c.nome AS categoria,
                       ROUND(AVG(av.nota), 1) AS media,
                       COUNT(av.id) AS total_avaliacoes
                FROM eventos e
                JOIN categorias c ON c.id = e.id_categoria
                JOIN avaliacoes av ON av.id_evento = e.id
                WHERE e.data_evento >= CURDATE()
                GROUP BY e.id
                HAVING COUNT(av.id) >= %s AND AVG(av.nota) >= %s
                ORDER BY AVG(av.nota) DESC, COUNT(av.id) DESC
                LIMIT 12
            """, (DESTAQUE_MIN_AVALIACOES, DESTAQUE_MEDIA_MINIMA))
            lista = cursor.fetchall()
    finally:
        conexao.close()

    return render_template("destaques.html", eventos=lista)


# ---------- Detalhes do evento e avaliações ----------
@app.route("/evento/<int:id_evento>")
def detalhe_evento(id_evento):
    conexao = conectar()
    try:
        with conexao.cursor() as cursor:
            cursor.execute("""
                SELECT e.id, e.titulo, e.descricao, e.endereco, e.bairro,
                       e.gratuito, e.preco, e.imagem, e.id_organizador,
                       DATE_FORMAT(e.data_evento, '%%d/%%m/%%Y') AS data_br,
                       TIME_FORMAT(e.horario, '%%H:%%i') AS hora,
                       c.nome AS categoria,
                       u.nome AS organizador,
                       (SELECT ROUND(AVG(nota), 1) FROM avaliacoes WHERE id_evento = e.id) AS media,
                       (SELECT COUNT(*) FROM avaliacoes WHERE id_evento = e.id) AS total_avaliacoes
                FROM eventos e
                JOIN categorias c ON c.id = e.id_categoria
                JOIN usuarios u ON u.id = e.id_organizador
                WHERE e.id = %s
            """, (id_evento,))
            evento = cursor.fetchone()
            if not evento:
                abort(404)

            cursor.execute("""
                SELECT a.nome
                FROM acessibilidades a
                JOIN evento_acessibilidade ea ON ea.id_acessibilidade = a.id
                WHERE ea.id_evento = %s
                ORDER BY a.nome
            """, (id_evento,))
            acessibilidades = cursor.fetchall()

            cursor.execute("""
                SELECT av.nota, av.comentario, u.nome AS autor,
                       DATE_FORMAT(av.criado_em, '%%d/%%m/%%Y') AS data_br
                FROM avaliacoes av
                JOIN usuarios u ON u.id = av.id_usuario
                WHERE av.id_evento = %s
                ORDER BY av.criado_em DESC
            """, (id_evento,))
            avaliacoes = cursor.fetchall()

            # avaliação anterior do usuário logado (para preencher o formulário)
            minha = None
            if "usuario_id" in session:
                cursor.execute(
                    "SELECT nota, comentario FROM avaliacoes WHERE id_evento = %s AND id_usuario = %s",
                    (id_evento, session["usuario_id"]),
                )
                minha = cursor.fetchone()
    finally:
        conexao.close()

    return render_template(
        "evento.html",
        evento=evento,
        acessibilidades=acessibilidades,
        avaliacoes=avaliacoes,
        minha=minha,
    )


@app.route("/evento/<int:id_evento>/avaliar", methods=["POST"])
def avaliar_evento(id_evento):
    if "usuario_id" not in session:
        flash("Faça login para avaliar um evento.", "erro")
        return redirect(url_for("login"))

    destino = url_for("detalhe_evento", id_evento=id_evento) + "#avaliacoes"

    nota_texto = request.form.get("nota", "")
    comentario = request.form.get("comentario", "").strip()

    if not nota_texto.isdigit() or not 1 <= int(nota_texto) <= 5:
        flash("Escolha uma nota de 1 a 5 estrelas.", "erro")
        return redirect(destino)

    if len(comentario) > 1000:
        flash("O comentário pode ter no máximo 1000 caracteres.", "erro")
        return redirect(destino)

    conexao = conectar()
    try:
        with conexao.cursor() as cursor:
            cursor.execute("SELECT id_organizador FROM eventos WHERE id = %s", (id_evento,))
            evento = cursor.fetchone()
            if not evento:
                abort(404)

            if evento["id_organizador"] == session["usuario_id"]:
                flash("Você não pode avaliar o seu próprio evento.", "erro")
                return redirect(destino)

            # se a pessoa já avaliou, atualiza a avaliação em vez de duplicar
            cursor.execute(
                """INSERT INTO avaliacoes (id_evento, id_usuario, nota, comentario)
                   VALUES (%s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE nota = VALUES(nota), comentario = VALUES(comentario)""",
                (id_evento, session["usuario_id"], int(nota_texto), comentario or None),
            )
        conexao.commit()
    finally:
        conexao.close()

    flash("Avaliação registrada. Obrigado!", "sucesso")
    return redirect(destino)


# ---------- Cadastro de evento ----------
def pagina_formulario(categorias, acessibilidades, dados):
    return render_template(
        "cadastrar_evento.html",
        categorias=categorias,
        acessibilidades=acessibilidades,
        dados=dados,
        hoje=date.today().isoformat(),
    )


@app.route("/eventos/novo", methods=["GET", "POST"])
@organizador_required
def novo_evento():
    conexao = conectar()
    try:
        with conexao.cursor() as cursor:
            cursor.execute("SELECT id, nome FROM categorias ORDER BY nome")
            categorias = cursor.fetchall()
            cursor.execute("SELECT id, nome FROM acessibilidades ORDER BY nome")
            acessibilidades = cursor.fetchall()

            if request.method == "GET":
                return pagina_formulario(categorias, acessibilidades, MultiDict())

            # --- lê o que veio do formulário ---
            titulo = request.form.get("titulo", "").strip()
            descricao = request.form.get("descricao", "").strip()
            data_texto = request.form.get("data", "")
            horario_texto = request.form.get("horario", "")
            endereco = request.form.get("endereco", "").strip()
            bairro = request.form.get("bairro", "").strip()
            id_categoria = request.form.get("categoria", "")
            gratuito = request.form.get("gratuito") == "1"
            preco_texto = request.form.get("preco", "").strip().replace(",", ".")
            ids_acessibilidade = request.form.getlist("acessibilidades")
            arquivo = request.files.get("imagem")

            # --- valida ---
            erros = []

            if not titulo or not descricao or not endereco:
                erros.append("Preencha título, descrição e endereço.")

            data_evento = None
            try:
                data_evento = datetime.strptime(data_texto, "%Y-%m-%d").date()
                if data_evento < date.today():
                    erros.append("A data do evento não pode estar no passado.")
            except ValueError:
                erros.append("Informe uma data válida.")

            try:
                datetime.strptime(horario_texto, "%H:%M")
            except ValueError:
                erros.append("Informe um horário válido.")

            if id_categoria not in {str(c["id"]) for c in categorias}:
                erros.append("Escolha uma categoria.")

            preco = None
            if not gratuito:
                if re.fullmatch(r"\d+(\.\d{1,2})?", preco_texto):
                    preco = preco_texto
                else:
                    erros.append("Informe o preço do ingresso (exemplo: 25,00).")

            extensao = ""
            tem_imagem = bool(arquivo and arquivo.filename)
            if tem_imagem:
                if "." in arquivo.filename:
                    extensao = arquivo.filename.rsplit(".", 1)[-1].lower()
                if extensao not in EXTENSOES_PERMITIDAS:
                    erros.append("A imagem precisa ser PNG, JPG, JPEG ou WEBP.")

            if erros:
                for mensagem in erros:
                    flash(mensagem, "erro")
                return pagina_formulario(categorias, acessibilidades, request.form)

            # --- salva a imagem (com nome aleatório, por segurança) ---
            nome_imagem = None
            if tem_imagem:
                os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
                nome_arquivo = uuid.uuid4().hex + "." + extensao
                arquivo.save(os.path.join(app.config["UPLOAD_FOLDER"], nome_arquivo))
                nome_imagem = "uploads/" + nome_arquivo

            # --- grava o evento ---
            cursor.execute(
                """INSERT INTO eventos
                   (titulo, descricao, data_evento, horario, endereco, bairro,
                    gratuito, preco, imagem, id_categoria, id_organizador)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (titulo, descricao, data_evento, horario_texto, endereco, bairro or None,
                 1 if gratuito else 0, preco, nome_imagem,
                 int(id_categoria), session["usuario_id"]),
            )
            id_evento = cursor.lastrowid

            # --- grava as acessibilidades marcadas ---
            ids_validos = {str(a["id"]) for a in acessibilidades}
            vinculos = [(id_evento, int(i)) for i in set(ids_acessibilidade) if i in ids_validos]
            if vinculos:
                cursor.executemany(
                    "INSERT INTO evento_acessibilidade (id_evento, id_acessibilidade) VALUES (%s, %s)",
                    vinculos,
                )

        conexao.commit()
    finally:
        conexao.close()

    flash("Evento cadastrado com sucesso!", "sucesso")
    return redirect(url_for("eventos"))


@app.errorhandler(413)
def arquivo_grande(erro):
    flash("A imagem é grande demais. O limite é 5 MB.", "erro")
    return redirect(url_for("novo_evento"))


if __name__ == "__main__":
    app.run(debug=True)