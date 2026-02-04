import streamlit as st
import pandas as pd

st.set_page_config(page_title="CLT vs PJ (Regras 2026)", layout="wide")

# -----------------------
# Helpers BR
# -----------------------
def brl(x: float) -> str:
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def style_money(df: pd.DataFrame, money_cols: list[str]) -> "pd.io.formats.style.Styler":
    fmt = {c: brl for c in money_cols if c in df.columns}
    return df.style.format(fmt)

# -----------------------
# Regras 2026 - INSS empregado (progressivo)
# Fonte: gov.br INSS (Jan/2026) - faixas 7,5% a 14% e teto 8.475,55
# -----------------------
INSS_BRACKETS_2026 = [
    (1621.00, 0.075),
    (2902.84, 0.09),
    (4354.27, 0.12),
    (8475.55, 0.14),
]

def calc_inss_clt_2026(salario_bruto: float) -> float:
    if salario_bruto <= 0:
        return 0.0
    contrib = 0.0
    base_prev = 0.0
    for teto, aliq in INSS_BRACKETS_2026:
        faixa = min(salario_bruto, teto) - base_prev
        if faixa > 0:
            contrib += faixa * aliq
            base_prev = teto
        if salario_bruto <= teto:
            break
    return contrib

# -----------------------
# Regras 2026 - IRRF mensal + desconto simplificado + dedução dependente + tabela de redução mensal
# Fonte: Receita Federal - Tributação 2026
# -----------------------
IR_BRACKETS_2026 = [
    (2428.80, 0.00, 0.00),
    (2826.65, 0.075, 182.16),
    (3751.05, 0.15, 394.16),
    (4664.68, 0.225, 675.49),
    (float("inf"), 0.275, 908.73),
]

DEDUCAO_DEPENDENTE_2026 = 189.59
DESCONTO_SIMPLIFICADO_MENSAL_2026 = 607.20

def ir_reducao_mensal_2026(rend_tributavel_sujeito_inc_mensal: float, imposto_calculado: float) -> float:
    """
    Tabela de Redução Mensal (Receita, 2026):
      - até 5.000: até 312,89 (de modo que o imposto devido seja zero)
      - 5.000,01 a 7.350: 978,62 - (0,133145 * rendimentos tributáveis)
      - acima de 7.350: 0
    """
    rt = max(0.0, rend_tributavel_sujeito_inc_mensal)
    if rt <= 5000.00:
        return min(imposto_calculado, 312.89)  # limita ao imposto devido
    if rt <= 7350.00:
        return max(0.0, 978.62 - (0.133145 * rt))
    return 0.0

def calc_irrf_mensal_2026(
    rend_tributavel_sujeito_inc_mensal: float,
    usar_desconto_simplificado: bool,
    dependentes: int,
) -> float:
    """
    Modelo simplificado de folha:
      - Base tributável = (rendimentos sujeitos à incidência mensal) - (desconto simplificado OU dedução por dependente)
      - Aplica tabela mensal progressiva
      - Aplica tabela de redução mensal 2026
    """
    rt = max(0.0, rend_tributavel_sujeito_inc_mensal)
    if rt == 0:
        return 0.0

    if usar_desconto_simplificado:
        base = max(0.0, rt - DESCONTO_SIMPLIFICADO_MENSAL_2026)
    else:
        base = max(0.0, rt - (max(0, dependentes) * DEDUCAO_DEPENDENTE_2026))

    imposto = 0.0
    for limite, aliq, deducao in IR_BRACKETS_2026:
        if base <= limite:
            imposto = max(0.0, base * aliq - deducao)
            break

    reducao = ir_reducao_mensal_2026(rt, imposto)
    return max(0.0, imposto - reducao)

# -----------------------
# PLR (opcional): Tabela anual específica (Receita, "Participação nos Lucros ou Resultados")
# Para v1: usuário pode informar PLR como "líquida" ou pedir cálculo de IR sobre PLR.
# -----------------------
PLR_BRACKETS_ANUAL = [
    (8214.40, 0.00, 0.00),
    (9922.28, 0.075, 616.08),
    (13167.00, 0.15, 1360.25),
    (16380.38, 0.225, 2347.78),
    (float("inf"), 0.275, 3166.80),
]

def calc_ir_plr_anual(plr_bruta: float) -> float:
    base = max(0.0, plr_bruta)
    for limite, aliq, deducao in PLR_BRACKETS_ANUAL:
        if base <= limite:
            return max(0.0, base * aliq - deducao)
    return 0.0

# -----------------------
# UI
# -----------------------
st.title("CLT vs PJ — Comparador (Regras 2026)")
st.info(
    "⚠️ Esta calculadora usa regras **de 2026** para INSS e IRRF (tabela mensal + redução mensal). "
    "Se a legislação mudar, é preciso atualizar as tabelas/regras."
)

tab1, tab2, tab3 = st.tabs(["Comparador", "Detalhes de Descontos", "Colinha MEI x ME"])

with tab1:
    st.subheader("Entradas")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("### CLT")
        clt_bruto = st.number_input("Salário CLT bruto mensal (R$)", min_value=0.0, step=100.0, format="%.2f", value=7000.0)
        clt_vr = st.number_input("VR / VA mensal (R$)", min_value=0.0, step=50.0)
        clt_saude = st.number_input(
            "Plano de saúde (quanto valeria para você por mês?) (R$)",
            min_value=0.0, step=50.0,
            help="Ex: quanto você pagaria por um plano similar se fosse PJ"
        )
        clt_odonto = st.number_input(
            "Plano odontológico (valor mensal estimado) (R$)",
            min_value=0.0, step=20.0,
            help="Ex: quanto você pagaria por um plano similar se fosse PJ"
        )
        clt_outros = st.number_input("Outros benefícios (R$)", min_value=0.0, step=50.0, help="Ex: auxílio homeoffice, transporte, etc.")
        clt_benef_mensal = clt_vr + clt_saude + clt_odonto + clt_outros

        clt_plr_anual = st.number_input("PLR anual (R$) (opcional)", min_value=0.0, step=500.0, format="%.2f", value=0.0)
        plr_informada_liquida = st.toggle("PLR informada já é líquida (não calcular IR sobre PLR)", value=True)
        dependentes = st.number_input("Dependentes (para IRRF) (opcional)", min_value=0, step=1, value=0)
        clt_descontos_folha = st.number_input(
            "Descontos em folha (opcional) (R$)",
            min_value=0.0, step=50.0, format="%.2f", value=0.0, help="(ex: desconto VR/VA, coparticipação, sindicato)"
        )
        usar_desconto_simplificado = st.toggle(
            "Usar desconto simplificado no IRRF (R$ 607,20/mês)",
            value=True,
            help=(
                "O desconto simplificado reduz automaticamente a base de cálculo do IR em R$ 607,20 por mês (teto máximo). (regra 2026).\n\n"
                "Geralmente é a melhor opção para quem tem poucos ou nenhum dependente.\n"
                "Se você tem muitos dependentes, desative para usar a dedução por dependentes."
            )
        )
        incluir_fgts_como_beneficio = st.toggle("Incluir FGTS (8% do bruto) como benefício/patrimônio", value=True)

    with c2:
        st.markdown("### PJ")
        pj_bruto = st.number_input("Salário/Faturamento PJ mensal (R$)", min_value=0.0, step=100.0, format="%.2f", value=9000.0)
        pj_benef_mensal = st.number_input("Benefícios PJ mensais (se houver) (R$)", min_value=0.0, step=50.0, format="%.2f", value=0.0)
        pj_aliquota_pct = st.number_input("Imposto PJ efetivo (%) (Simples/Lucro Presumido etc.)", min_value=0.0, max_value=60.0, step=0.5, format="%.2f", value=6.0)
        pj_contador = st.number_input("Contador (R$/mês)", min_value=0.0, step=50.0, format="%.2f", value=200.0)
        pj_reserva_pct = st.number_input(
            "Reserva PJ para 13º + férias + 1/3 (%) (opcional)",
            min_value=0.0, max_value=40.0, step=0.5, format="%.2f", value=0.0,
            help="Se você quer simular que no PJ você separa dinheiro para descanso e 13º. Exemplo comum: 16% a 20%."
        )

    st.divider()

    # -----------------------
    # Cálculos CLT
    # -----------------------
    inss = calc_inss_clt_2026(clt_bruto)
    rend_sujeito_ir = max(0.0, clt_bruto - inss)
    irrf = calc_irrf_mensal_2026(rend_sujeito_ir, usar_desconto_simplificado, dependentes)

    clt_liq_mensal = max(0.0, clt_bruto - inss - irrf - clt_descontos_folha)

    # FGTS benefício (8% bruto) — padrão CLT
    fgts_mensal = clt_bruto * 0.08 if incluir_fgts_como_beneficio else 0.0
    fgts_anual = fgts_mensal * 12

    # Direitos CLT anuais
    decimo_terceiro = clt_bruto
    ferias_remuneradas = clt_bruto
    adicional_um_terco = clt_bruto / 3.0

    # PLR
    if plr_informada_liquida:
        plr_liquida = clt_plr_anual
        ir_plr = 0.0
    else:
        ir_plr = calc_ir_plr_anual(clt_plr_anual)
        plr_liquida = max(0.0, clt_plr_anual - ir_plr)

    # Total anual CLT (cash + benefícios + direitos + FGTS (patrimônio))
    clt_total_anual = (
        (clt_liq_mensal * 12)
        + (clt_benef_mensal * 12)
        + decimo_terceiro
        + ferias_remuneradas
        + adicional_um_terco
        + plr_liquida
        + fgts_anual
    )

    # Média mensal (para comparar "no mês" de forma justa)
    clt_media_mensal_total = clt_total_anual / 12.0

    # -----------------------
    # Cálculos PJ
    # -----------------------
    pj_aliquota = pj_aliquota_pct / 100.0
    pj_imposto = pj_bruto * pj_aliquota
    pj_reserva = pj_bruto * (pj_reserva_pct / 100.0)

    # "líquido PJ" mensal (modelo simples)
    pj_liq_mensal = max(0.0, pj_bruto - pj_imposto - pj_contador - pj_reserva)
    pj_total_anual = (pj_liq_mensal * 12) + (pj_benef_mensal * 12)
    pj_media_mensal_total = pj_total_anual / 12.0

    # -----------------------
    # Resultado
    # -----------------------
    colA, colB, colC, colD = st.columns(4)
    colA.metric("CLT — líquido mês (salário)", f"R$ {brl(clt_liq_mensal)}")
    colB.metric("CLT — média mensal total", f"R$ {brl(clt_media_mensal_total)}")
    colC.metric("PJ — líquido mês", f"R$ {brl(pj_liq_mensal)}")
    colD.metric("PJ — média mensal total", f"R$ {brl(pj_media_mensal_total)}")

    st.divider()

    col1, col2, col3 = st.columns(3)
    col1.metric("CLT — total anual (com tudo)", f"R$ {brl(clt_total_anual)}")
    col2.metric("PJ — total anual (com tudo)", f"R$ {brl(pj_total_anual)}")
    diff_anual = pj_total_anual - clt_total_anual
    col3.metric("Diferença anual (PJ - CLT)", f"R$ {brl(diff_anual)}")

    # Quem compensa mais (mensal e anual)
    mensal_vencedor = "PJ" if pj_media_mensal_total > clt_media_mensal_total else "CLT"
    anual_vencedor = "PJ" if pj_total_anual > clt_total_anual else "CLT"

    if mensal_vencedor == "PJ":
        st.success("✅ **No mês (média)**, **PJ compensa mais** pelos parâmetros atuais.")
    else:
        st.success("✅ **No mês (média)**, **CLT compensa mais** pelos parâmetros atuais.")

    if anual_vencedor == "PJ":
        st.success("✅ **No ano**, **PJ compensa mais** pelos parâmetros atuais.")
    else:
        st.success("✅ **No ano**, **CLT compensa mais** pelos parâmetros atuais.")

    st.divider()

    # Tabela resumo (mês e ano)
    df_resumo = pd.DataFrame([
        {
            "Regime": "CLT",
            "Líquido mensal": clt_liq_mensal,
            "Benefícios mensais": clt_benef_mensal,
            "FGTS mensal (patrimônio)": fgts_mensal,
            "Média mensal total": clt_media_mensal_total,
            "Total anual (com tudo)": clt_total_anual,
        },
        {
            "Regime": "PJ",
            "Líquido mensal": pj_liq_mensal,
            "Benefícios mensais": pj_benef_mensal,
            "FGTS mensal (patrimônio)": 0.0,
            "Média mensal total": pj_media_mensal_total,
            "Total anual (com tudo)": pj_total_anual,
        },
    ])

    st.subheader("Resumo comparativo")
    st.dataframe(
        style_money(df_resumo,
                    ["Líquido mensal", "Benefícios mensais", "FGTS mensal (patrimônio)", "Média mensal total",
                     "Total anual (com tudo)"]),
        use_container_width=True
    )

with tab2:
    st.subheader("Detalhes de descontos/custos (mensal) — Regras 2026")
    st.caption("A ideia aqui é você entender exatamente o que está entrando e saindo em cada regime.")

    # Recalcula usando os valores já preenchidos na aba 1 (Streamlit mantém estado)
    inss = calc_inss_clt_2026(clt_bruto)
    rend_sujeito_ir = max(0.0, clt_bruto - inss)
    irrf = calc_irrf_mensal_2026(rend_sujeito_ir, usar_desconto_simplificado, dependentes)
    clt_liq_mensal = max(0.0, clt_bruto - inss - irrf)
    fgts_mensal = clt_bruto * 0.08 if incluir_fgts_como_beneficio else 0.0

    pj_aliquota = pj_aliquota_pct / 100.0
    pj_imposto = pj_bruto * pj_aliquota
    pj_reserva = pj_bruto * (pj_reserva_pct / 100.0)
    pj_liq_mensal = max(0.0, pj_bruto - pj_imposto - pj_contador - pj_reserva)

    df_clt = pd.DataFrame([
        {"Item": "Salário bruto (CLT)", "Tipo": "Base", "Mensal (R$)": clt_bruto},
        {"Item": "INSS (2026)", "Tipo": "Desconto", "Mensal (R$)": -inss},
        {"Item": "IRRF (2026)", "Tipo": "Desconto", "Mensal (R$)": -irrf},
        {"Item": "Descontos em folha (VR/VA etc.)", "Tipo": "Desconto", "Mensal (R$)": -clt_descontos_folha},
        {"Item": "Benefícios (VR/Plano/Odonto etc.)", "Tipo": "Benefício", "Mensal (R$)": clt_benef_mensal},
        {"Item": "FGTS (8% do bruto)", "Tipo": "Benefício (patrimônio)", "Mensal (R$)": fgts_mensal},
        {"Item": "Líquido mensal (salário)", "Tipo": "Resultado", "Mensal (R$)": clt_liq_mensal},
    ])

    df_pj = pd.DataFrame([
        {"Item": "Faturamento/Salário (PJ)", "Tipo": "Base", "Mensal (R$)": pj_bruto},
        {"Item": f"Imposto PJ ({pj_aliquota_pct:.2f}%)", "Tipo": "Custo", "Mensal (R$)": -pj_imposto},
        {"Item": "Contador", "Tipo": "Custo", "Mensal (R$)": -pj_contador},
        {"Item": f"Reserva 13º/Férias ({pj_reserva_pct:.2f}%)", "Tipo": "Reserva", "Mensal (R$)": -pj_reserva},
        {"Item": "Benefícios (se houver)", "Tipo": "Benefício", "Mensal (R$)": pj_benef_mensal},
        {"Item": "Líquido mensal", "Tipo": "Resultado", "Mensal (R$)": pj_liq_mensal},
    ])

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("### CLT (mensal)")
        st.dataframe(style_money(df_clt, ["Mensal (R$)"]), use_container_width=True)
        st.caption("Nota: FGTS não é dinheiro na conta todo mês — é depósito em conta vinculada (patrimônio).")
    with c2:
        st.markdown("### PJ (mensal)")
        st.dataframe(style_money(df_pj, ["Mensal (R$)"]), use_container_width=True)
        st.caption("Nota: PJ real pode ter pró-labore/INSS/IRPF etc. Aqui usamos alíquota efetiva informada por você.")

with tab3:
    st.subheader("Colinha rápida: MEI x ME (para Dev)")

    st.markdown(
        """
**MEI (Microempreendedor Individual)**  
- Geralmente tem **teto de faturamento anual** (muito menor).  
- Nem todas as atividades/profissões entram como MEI (depende do CNAE).  

**ME (Microempresa) / Simples Nacional**  
- Tem teto bem maior e costuma ser o caminho mais comum para PJ de dev quando passa do teto do MEI.  
- A alíquota efetiva varia bastante (Anexo, Fator R, folha, CNAE etc.).  
"""
    )

    st.info(
        "Sugestão prática: use esta calculadora com a **alíquota efetiva (%)** que seu contador te passa "
        "— é o número que mais manda no resultado PJ."
    )

    # Valores informativos (sem prometer enquadramento)
    st.markdown("### Limites (referências)")
    df_lim = pd.DataFrame([
        {"Item": "MEI — teto anual (legislação vigente)", "Valor": "R$ 81.000/ano (média R$ 6.750/mês)"},
        {"Item": "Simples Nacional — teto anual (ME/EPP)", "Valor": "até R$ 4.800.000/ano (regra geral)"},
    ])
    st.dataframe(df_lim, use_container_width=True)

    st.caption(
        "Atenção: enquadramento depende de atividade/CNAE e regras específicas. Confira com contador para o seu caso."
    )
