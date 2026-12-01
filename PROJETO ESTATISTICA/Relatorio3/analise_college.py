import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import mean_squared_error
from sklearn.model_selection import train_test_split
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.stats.anova import anova_lm
from statsmodels.stats.outliers_influence import variance_inflation_factor

# ==============================================================================
# 1. CARREGAR E LIMPAR OS DADOS
# ==============================================================================
dados = sm.datasets.get_rdataset("College", "ISLR").data
dados.columns = dados.columns.str.replace(".", "_", regex=False)
print(
    f"Base carregada: {dados.shape[0]} universidades e {dados.shape[1]}"
    " colunas."
)
print(f"Dados faltantes: {dados.isnull().sum().sum()}\n")

# ==============================================================================
# 2. DIVIDIR EM TREINO (70%) E TESTE (30%) ANTES DA EXPLORAÇÃO
# ==============================================================================
# Evita data leakage visual e garante que o teste seja 100% inédito
treino, teste = train_test_split(dados, test_size=0.30, random_state=42)

# ==============================================================================
# 3. GERAR GRÁFICOS EXPLORATÓRIOS APENAS COM OS DADOS DE TREINO
# ==============================================================================
treino.boxplot(column="Apps", by="Private", figsize=(6, 4))
plt.title("Inscrições (Apps) por Tipo de Universidade (Treino)")
plt.suptitle("")
plt.xlabel("Privada (No = Pública | Yes = Privada)")
plt.ylabel("Número de Inscrições")
plt.tight_layout()
plt.savefig("grafico_1_boxplot.png", dpi=300)
plt.close()

plt.figure(figsize=(10, 8))
sns.heatmap(
    treino.drop(columns="Private").corr(),
    annot=True,
    fmt=".2f",
    cmap="RdBu_r",
    vmin=-1,
    vmax=1,
)
plt.title("Correlação entre as Variáveis - Base Treino")
plt.tight_layout()
plt.savefig("grafico_2_correlacao.png", dpi=300)
plt.close()


# ==============================================================================
# 4. AJUSTAR MODELOS E VERIFICAR MULTICOLINEARIDADE (VIF)
# ==============================================================================
def calcular_vif(df, colunas_num):
  X = sm.add_constant(df[colunas_num])
  vifs = [
      variance_inflation_factor(X.values, i) for i in range(1, X.shape[1])
  ]
  return pd.Series(vifs, index=colunas_num).sort_values(ascending=False)


explicativas_completas = [c for c in treino.columns if c != "Apps"]
num_cols_completas = [c for c in explicativas_completas if c != "Private"]

print("--- TOP 5 MAIORES VIF - MODELO COMPLETO (> 10 indica repetição) ---")
print(calcular_vif(treino, num_cols_completas).head(5).round(2), "\n")

# Ajuste dos 3 modelos candidatos (Simples, Completo e Enxuto)
m0_simples = smf.ols("Apps ~ Accept", data=treino).fit()
m1_completo = smf.ols(
    "Apps ~ " + " + ".join(explicativas_completas), data=treino
).fit()

formula_final = (
    "Apps ~ Private + Accept + Top10perc + Outstate + Room_Board + Expend +"
    " Grad_Rate"
)
m_final_ols = smf.ols(formula_final, data=treino).fit()

# Verifica VIF do modelo final para comprovar ausência de multicolinearidade
num_cols_finais = [
    "Accept",
    "Top10perc",
    "Outstate",
    "Room_Board",
    "Expend",
    "Grad_Rate",
]
print("--- VIF DO MODELO FINAL ENXUTO ---")
print(calcular_vif(treino, num_cols_finais).round(2), "\n")

# Tabela comparativa dos 3 modelos candidatos (R2 Ajustado, AIC e BIC)
print("--- TABELA COMPARATIVA DOS 3 MODELOS CANDIDATOS ---")
comparacao_modelos = pd.DataFrame({
    "Modelo": [
        "M1: Simples (só Accept)",
        "M2: Completo (17 var)",
        "M3: Final Enxuto (7 var)",
    ],
    "R2_Ajustado": [
        round(m0_simples.rsquared_adj, 4),
        round(m1_completo.rsquared_adj, 4),
        round(m_final_ols.rsquared_adj, 4),
    ],
    "AIC": [
        round(m0_simples.aic, 1),
        round(m1_completo.aic, 1),
        round(m_final_ols.aic, 1),
    ],
    "BIC": [
        round(m0_simples.bic, 1),
        round(m1_completo.bic, 1),
        round(m_final_ols.bic, 1),
    ],
})
print(comparacao_modelos.to_string(index=False), "\n")

# Teste F (ANOVA) comparando o modelo enxuto contra o completo
print("--- TESTE ANOVA (MODELO FINAL vs COMPLETO) ---")
print(anova_lm(m_final_ols, m1_completo), "\n")

# Ajuste final com erros-padrão robustos (HC3) contra heterocedasticidade
m_final = smf.ols(formula_final, data=treino).fit(cov_type="HC3")

print("--- RESULTADOS DO MODELO FINAL (ERROS-PADRÃO ROBUSTOS HC3) ---")
print(m_final.summary().tables[1], "\n")

# ==============================================================================
# 5. ANÁLISE DE DIAGNÓSTICO E TESTE DE PONTOS INFLUENTES (DISTÂNCIA DE COOK)
# ==============================================================================
infl = m_final_ols.get_influence()
res_pad = infl.resid_studentized_internal
cook = infl.cooks_distance[0]

fig, axes = plt.subplots(1, 3, figsize=(15, 4))
axes[0].scatter(m_final.fittedvalues, res_pad, alpha=0.6)
axes[0].axhline(0, color="red", linestyle="--")
axes[0].set_title("Resíduos vs Valores Previstos")

sm.qqplot(res_pad, line="45", ax=axes[1])
axes[1].set_title("Q-Q Plot (Normalidade)")

axes[2].stem(range(len(cook)), cook, markerfmt=",")
axes[2].axhline(4 / len(treino), color="red", linestyle="--")
axes[2].set_title("Distância de Cook (Pontos Influentes)")
plt.tight_layout()
plt.savefig("grafico_3_diagnostico.png", dpi=300)
plt.close()

# ==============================================================================
# 6. PROVA FINAL NA BASE DE TESTE (30% ESCONDIDOS) E IMPACTO DE OUTLIERS
# ==============================================================================
pred_teste = m_final.get_prediction(teste).summary_frame(alpha=0.05)
rmse_treino = np.sqrt(mean_squared_error(treino["Apps"], m_final.fittedvalues))
rmse_teste = np.sqrt(mean_squared_error(teste["Apps"], pred_teste["mean"]))

print("--- ERRO MÉDIO DAS PREVISÕES (RMSE) ---")
print(f"Erro no Treino: {rmse_treino:.1f} inscrições")
print(f"Erro no Teste:  {rmse_teste:.1f} inscrições\n")

# Teste removendo os pontos influentes detectados pela Distância de Cook
limite_cook = 4 / len(treino)
mascara_influentes = cook > limite_cook
qtd_influentes = mascara_influentes.sum()

treino_sem_influentes = treino.loc[~mascara_influentes]
m_sem_influentes = smf.ols(formula_final, data=treino_sem_influentes).fit()
pred_sem_influentes = m_sem_influentes.predict(teste)
rmse_teste_sem = np.sqrt(mean_squared_error(teste["Apps"], pred_sem_influentes))

print(
    f"--- IMPACTO DE REMOVER OS {qtd_influentes} PONTOS INFLUENTES (COOK >"
    f" {limite_cook:.4f}) ---"
)
teste_atipicos = pd.DataFrame({
    "Cenario": [
        "Com todos os pontos (Original)",
        f"Sem os {qtd_influentes} pontos influentes",
    ],
    "R2_Ajustado_Treino": [
        round(m_final_ols.rsquared_adj, 4),
        round(m_sem_influentes.rsquared_adj, 4),
    ],
    "RMSE_Base_Teste": [round(rmse_teste, 1), round(rmse_teste_sem, 1)],
})
print(teste_atipicos.to_string(index=False), "\n")

print("--- EXEMPLO DE PREVISÃO (REAL vs PREVISTO + INTERVALOS) ---")
tabela_prev = pd.DataFrame({
    "Real": teste["Apps"].iloc[:4].values,
    "Previsto": pred_teste["mean"].iloc[:4].round(0).values,
    "IC_Min": pred_teste["mean_ci_lower"].iloc[:4].round(0).values,
    "IC_Max": pred_teste["mean_ci_upper"].iloc[:4].round(0).values,
    "IP_Min": pred_teste["obs_ci_lower"].iloc[:4].round(0).values,
    "IP_Max": pred_teste["obs_ci_upper"].iloc[:4].round(0).values,
})
print(tabela_prev.to_string(index=False), "\n")

# Gráfico visual comparando Real vs Previsto na base de teste
plt.figure(figsize=(7, 5))
plt.scatter(
    teste["Apps"],
    pred_teste["mean"],
    alpha=0.6,
    color="#1f77b4",
    label="Universidades (Teste)",
)
limite_max = max(teste["Apps"].max(), pred_teste["mean"].max())
plt.plot(
    [0, limite_max],
    [0, limite_max],
    color="red",
    linestyle="--",
    linewidth=2,
    label="Previsão Perfeita (y = x)",
)
plt.title(
    f"Previsão na Base de Teste: Real vs. Previsto (RMSE = {rmse_teste:.0f})"
)
plt.xlabel("Número Real de Inscrições (Apps)")
plt.ylabel("Número Previsto pelo Modelo")
plt.legend()
plt.tight_layout()
plt.savefig("grafico_4_previsao_teste.png", dpi=300)
plt.close()

print(
    "Execução concluída! Os 4 gráficos PNG e todas as tabelas foram gerados."
)