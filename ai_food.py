import os
import time
from io import BytesIO
from typing import List

import requests
import streamlit as st
from openai import OpenAI

# ==========================================
# 🔐 CONFIGURAÇÕES
# ==========================================

import os

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
LEONARDO_API_KEY = os.getenv("LEONARDO_API_KEY")


LOGO_PATH = "logo_ai_food.png"            # sua logo
LOADING_GIF_PATH = "loading_cozinha.gif"  # gif de carregamento (opcional)

client = OpenAI(api_key=OPENAI_API_KEY)

# ==========================================
# PDF (estilo "livro de receitas")
# ==========================================

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors

    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False


def draw_page(canvas, doc):
    """
    Desenha borda, marca d'água e rodapé em cada página.
    """
    canvas.saveState()
    width, height = A4

    # === BORDA ===
    margin = 25
    canvas.setLineWidth(1)
    canvas.setStrokeColor(colors.HexColor("#E01724"))  # vermelho AI Food
    canvas.roundRect(
        margin, margin,
        width - 2 * margin,
        height - 2 * margin,
        10,
        stroke=1,
        fill=0,
    )

    # === MARCA D'ÁGUA (logo grande no centro) ===
    if LOGO_PATH and os.path.exists(LOGO_PATH):
        try:
            try:
                canvas.setFillAlpha(0.08)
            except Exception:
                pass

            wm_w, wm_h = 260, 260
            x = (width - wm_w) / 2
            y = (height - wm_h) / 2
            canvas.drawImage(LOGO_PATH, x, y, width=wm_w, height=wm_h, mask='auto')

            try:
                canvas.setFillAlpha(1)
            except Exception:
                pass
        except Exception:
            pass

    # === RODAPÉ ===
    footer = "AI Food - Sua refeição começa com uma ideia"
    canvas.setFont("Helvetica-Oblique", 9)
    canvas.setFillColor(colors.HexColor("#444444"))
    canvas.drawCentredString(width / 2, 18, footer)

    canvas.restoreState()


def gerar_pdf_receita(texto: str) -> bytes:
    """
    PDF estilizado como "livro de receitas".
    """

    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=50,
        leftMargin=50,
        topMargin=80,
        bottomMargin=50,
    )

    styles = getSampleStyleSheet()

    # Estilos
    titulo_style = ParagraphStyle(
        "Titulo",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=20,
        textColor=colors.HexColor("#B51218"),
        alignment=1,
        spaceAfter=14,
    )

    section_style = ParagraphStyle(
        "Section",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        textColor=colors.HexColor("#388E3C"),
        spaceBefore=10,
        spaceAfter=4,
    )

    body_style = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10.5,
        leading=14,
        spaceAfter=3,
    )

    macro_style = ParagraphStyle(
        "Macros",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        textColor=colors.HexColor("#1565C0"),
        leading=13,
        spaceAfter=4,
    )

    story = []
    linhas = texto.splitlines()

    # Descobrir título
    titulo_pdf = "Receita AI Food"
    for linha in linhas:
        ls = linha.strip().lstrip("#").strip()
        if ls.lower().startswith("nome da receita"):
            parts = ls.split(":", 1)
            if len(parts) == 2 and parts[1].strip():
                titulo_pdf = parts[1].strip()
            break

    # Logo discreta no topo
    if LOGO_PATH and os.path.exists(LOGO_PATH):
        try:
            story.append(Image(LOGO_PATH, width=65, height=65))
            story.append(Spacer(1, 4))
        except Exception:
            pass

    story.append(Paragraph(titulo_pdf, titulo_style))
    story.append(Spacer(1, 6))

    # Corpo
    for linha in linhas:
        t = linha.strip().lstrip("#").strip()
        if not t:
            story.append(Spacer(1, 4))
            continue

        # Seções
        if any(
            t.lower().startswith(prefix)
            for prefix in [
                "nome da receita",
                "tempo de preparo",
                "porções",
                "ingredientes",
                "modo de preparo",
                "dicas",
                "perfil",
                "macro",
                "fontes",
            ]
        ):
            story.append(Paragraph(t, section_style))
            continue

        # Macros
        if t.lower().startswith("- calor") or \
           t.lower().startswith("- prot") or \
           t.lower().startswith("- carb") or \
           t.lower().startswith("- gord"):
            story.append(Paragraph(t, macro_style))
            continue

        story.append(Paragraph(t, body_style))

    doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page)

    pdf = buffer.getvalue()
    buffer.close()
    return pdf


# ==========================================
# Funções auxiliares
# ==========================================

def limpar_lista_ingredientes(texto: str) -> List[str]:
    return [i.strip() for i in texto.split(",") if i.strip()]


# ==========================================
# 🔥 IA – Gerar receita
# ==========================================

def gerar_receita_com_ia(
    ingredientes: List[str],
    contexto: str,
    tempo_max: str,
    modo_preparo: str,
    dietas: List[str],
    variacao: int,
):
    if not ingredientes:
        return "Por favor, informe ao menos 1 ingrediente. 🙂"

    ingredientes_txt = ", ".join(ingredientes)
    dietas_txt = ", ".join(dietas) if dietas else "nenhuma dieta ou condição específica informada"

    system_msg = (
        "Você é um chef profissional brasileiro com foco em saúde. "
        "Crie receitas realistas, saborosas e seguras, respeitando as dietas/condições informadas: "
        "veganismo, low-carb, low-FODMAP, sem glúten, sem lactose, sem açúcar, diabéticos, "
        "dieta hipocalórica, dieta para hipertensão, fitness/saudável."
    )

    regras_dietas = """
INTERPRETAÇÃO DAS DIETAS (SE ESCOLHIDAS, RESPEITE SEMPRE):

- Vegana: sem qualquer ingrediente de origem animal (carne, frango, peixe, frutos do mar, ovos, leite, queijos, iogurte, mel, etc.).
- Low-carb: reduzir ao máximo carboidratos refinados (pão branco, macarrão tradicional, doces), priorizar proteínas e vegetais.
- Low-FODMAP: evitar grandes quantidades de feijão, lentilha, grão-de-bico, cebola, alho, trigo em excesso, alguns laticínios; fazer uma receita mais leve para o intestino.
- Sem glúten: não usar farinha de trigo, pão comum, macarrão tradicional, empanados com farinha de trigo; pode usar arroz, milho, batata, aveia sem glúten, etc.
- Sem lactose: não usar leite comum, creme de leite comum, queijos com lactose; pode usar leites vegetais ou produtos sem lactose.
- Sem açúcar: não usar açúcar refinado, mascavo, mel ou adoçantes calóricos; se precisar de dulçor, usar frutas ou adoçantes adequados.
- Diabéticos: evitar açúcar simples, sobremesas, sucos adoçados; focar em alimentos com baixo índice glicêmico e boa quantidade de fibras.
- Dieta hipocalórica: foco em menos calorias totais; usar pouca gordura, cortes magros e muitas verduras/legumes.
- Dieta para hipertensão: evitar excesso de sal, embutidos (salsicha, presunto, bacon em grande quantidade) e alimentos ultraprocessados; priorizar alimentos naturais e temperos frescos.
- Fitness / Saudável: balancear bem proteína, carboidratos complexos e gorduras boas; incluir legumes, verduras e, se possível, grãos integrais.
    """

    user_prompt = f"""
Quero UMA receita completa e deliciosa usando:

- Ingredientes disponíveis: {ingredientes_txt}
- Contexto: {contexto or "não informado"}
- Tempo máximo: {tempo_max}
- Modo de preparo preferido: {modo_preparo}
- Dietas específicas / necessidades de saúde: {dietas_txt}

{regras_dietas}

FORMATO OBRIGATÓRIO:

Nome da receita:
Tempo de preparo:
Porções:
Perfil da receita (descrição curta: ex. "prato leve e proteico", "refeição caseira e reconfortante"):

Ingredientes:
- item 1
- item 2
- ...

Modo de preparo:
1. passo 1
2. passo 2
3. ...

Dicas do chef:
- dica 1
- dica 2

Macros aproximadas (apenas uma estimativa, quando fizer sentido):
- Calorias: ~X kcal (estimativa)
- Proteínas: ~Y g (estimativa)
- Carboidratos: ~Z g (estimativa)
- Gorduras: ~W g (estimativa)

Fontes / inspiração:
- apenas referências genéricas seguras, como:
  - "Inspirada em pratos caseiros brasileiros."
  - "Similar a receitas de sites de culinária saudável."

Esta é a variação nº {variacao}. Evite repetir a ideia mais óbvia se estes ingredientes forem usados novamente.
"""

    try:
        completion = client.chat.completions.create(
            model="gpt-5.1",
            reasoning_effort="medium",
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_prompt},
            ],
        )
        return completion.choices[0].message.content.strip()

    except Exception as e:
        return f"Erro ao gerar receita:\n{e}"


# ==========================================
# 🖼 Leonardo – imagem do prato
# ==========================================

def gerar_imagem_prato(
    ingredientes: List[str],
    dietas: List[str],
):
    if not ingredientes:
        return None, "Sem ingredientes."

    ingredientes_txt = ", ".join(ingredientes)

    prompt = (
        "Ultra realistic 4K food photography of a Brazilian homemade dish, "
        f"clearly showing a meal prepared mainly with: {ingredientes_txt}. "
        "Soft natural lighting, appetizing, realistic plating, clean background. "
    )

    # Ajustes visuais conforme dietas
    if "Vegana" in dietas:
        prompt += "Entirely plant-based, no visible meat, fish, eggs or cheese, lots of colorful vegetables. "
    if "Low-carb" in dietas:
        prompt += "Low in visible starchy carbs like bread or pasta, focus on protein and vegetables. "
    if "Low-FODMAP" in dietas:
        prompt += "Light and gentle-looking dish, avoid visible large beans or heavy onion/garlic chunks. "
    if "Sem glúten" in dietas:
        prompt += "Avoid prominent bread or traditional wheat pasta as main element. "
    if "Sem lactose" in dietas:
        prompt += "Avoid obvious melted cheese or creamy dairy sauces on top. "
    if "Sem açúcar" in dietas or "Diabéticos" in dietas:
        prompt += "Clearly a savory dish, not a dessert, no sugary toppings. "
    if "Dieta hipocalórica" in dietas:
        prompt += "Portion size looks moderate and light, with many vegetables and little visible oil. "
    if "Dieta para hipertensão" in dietas:
        prompt += "Looks like a fresh, home-cooked meal with vegetables and no processed meats. "
    if "Fitness / Saudável" in dietas:
        prompt += "Balanced, colorful plate with protein, vegetables and possibly some whole grains. "

    create_url = "https://cloud.leonardo.ai/api/rest/v1/generations"
    headers = {
        "Authorization": f"Bearer {LEONARDO_API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "prompt": prompt,
        "modelId": "e316348f-7773-490e-adcd-46757c738eb7",
        "width": 1024,
        "height": 1024,
        "num_images": 1,
    }

    try:
        resp = requests.post(create_url, headers=headers, json=payload)
        data = resp.json()

        if "sdGenerationJob" not in data:
            return None, f"Erro gerando imagem: {data}"

        gen_id = data["sdGenerationJob"]["generationId"]

        # Polling
        for _ in range(12):
            time.sleep(3)
            r = requests.get(
                f"https://cloud.leonardo.ai/api/rest/v1/generations/{gen_id}",
                headers=headers
            ).json()

            gen = r.get("generations_by_pk")
            if gen and gen.get("generated_images"):
                url = gen["generated_images"][0]["url"]
                return requests.get(url).content, None

        return None, "Imagem demorou demais."
    except Exception as e:
        return None, str(e)


# ==========================================
# 🖥️ INTERFACE – AI Food
# ==========================================

st.set_page_config(page_title="AI Food – Receitas com IA", page_icon="🍽️", layout="centered")

# Logo + título
col_l, col_t = st.columns([1, 4])
with col_l:
    if os.path.exists(LOGO_PATH):
        st.image(LOGO_PATH, width=80)
with col_t:
    st.title("AI Food")
    st.caption("Sua refeição começa com uma ideia.")

st.write("Digite os ingredientes separados por vírgula (ex.: arroz, frango, salada).")

if "variacao" not in st.session_state:
    st.session_state.variacao = 1

if "ultima_receita" not in st.session_state:
    st.session_state.ultima_receita = ""

# Formulário
with st.form("form"):
    ingredientes_str = st.text_input("Ingredientes:", placeholder="arroz, frango, salada")
    contexto = st.text_input("Contexto (opcional):", placeholder="jantar rápido, almoço leve, pós-treino...")

    tempo = st.selectbox(
        "Tempo máximo:",
        ["Sem limite", "Até 15 minutos", "Até 30 minutos", "Até 45 minutos", "Até 1 hora"],
        index=2,
    )

    modo = st.selectbox(
        "Modo de preparo:",
        ["Qualquer", "Panela única", "Fogão", "Forno", "Airfryer"],
        index=0,
    )

    dietas = st.multiselect(
        "Dietas específicas / necessidades de saúde (opcionais):",
        [
            "Vegana",
            "Low-carb",
            "Low-FODMAP",
            "Sem glúten",
            "Sem lactose",
            "Sem açúcar",
            "Diabéticos",
            "Dieta hipocalórica",
            "Dieta para hipertensão",
            "Fitness / Saudável",
        ],
    )

    gerar = st.form_submit_button("✨ Gerar receita")

nova_var = st.button("🔁 Nova variação com os mesmos ingredientes")

# Geração
if gerar or nova_var:
    ing = limpar_lista_ingredientes(ingredientes_str)

    if not ing:
        st.warning("Informe ao menos 1 ingrediente.")
    else:
        if gerar:
            st.session_state.variacao = 1
        else:
            st.session_state.variacao += 1

        st.markdown("---")

        # LOADING (GIF)
        loading = st.empty()
        with loading.container():
            st.markdown("### 👩‍🍳 Estamos preparando a sua receita com carinho, aguarde um pouquinho...")
            if os.path.exists(LOADING_GIF_PATH):
                st.image(LOADING_GIF_PATH, width=240)

        # Spinner enquanto IA gera tudo
        with st.spinner("Gerando receita com IA..."):
            receita = gerar_receita_com_ia(
                ing, contexto, tempo, modo, dietas,
                st.session_state.variacao
            )

            img_bytes, msg = gerar_imagem_prato(
                ing, dietas
            )

        # Remove tela "gerando"
        loading.empty()

        # Resultado
        st.subheader("🍽 Receita sugerida")
        st.session_state.ultima_receita = receita
        st.markdown(receita)

        st.markdown("### 📸 Visual do prato sugerido")
        if img_bytes:
            st.image(img_bytes, use_column_width=True)
        else:
            st.caption(msg)

# PDF
st.markdown("---")
st.subheader("📄 Exportar receita")

if st.session_state.ultima_receita:
    if REPORTLAB_AVAILABLE:
        pdf_bytes = gerar_pdf_receita(st.session_state.ultima_receita)
        st.download_button(
            "📥 Baixar PDF",
            data=pdf_bytes,
            file_name="receita_ai_food.pdf",
            mime="application/pdf"
        )
    else:
        st.warning("Instale reportlab: `pip install reportlab`")
else:
    st.caption("Gere uma receita primeiro.")
