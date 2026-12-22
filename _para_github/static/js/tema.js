const botao = document.getElementById("botao-tema");
const raiz = document.documentElement;

function aplicarTema(tema) {
  raiz.setAttribute("data-tema", tema);
  botao.textContent = tema === "escuro" ? "☀️ Claro" : "🌙 Escuro";
  try { localStorage.setItem("tema", tema); } catch (e) {}
}

// Ao abrir a página: usa o tema salvo ou o do sistema do usuário
let temaInicial = "claro";
try { temaInicial = localStorage.getItem("tema") || temaInicial; } catch (e) {}
if (!localStorage.getItem("tema") && window.matchMedia("(prefers-color-scheme: dark)").matches) {
  temaInicial = "escuro";
}
aplicarTema(temaInicial);

// Ao clicar no botão: alterna entre claro e escuro
botao.addEventListener("click", function () {
  const atual = raiz.getAttribute("data-tema") === "escuro" ? "escuro" : "claro";
  aplicarTema(atual === "escuro" ? "claro" : "escuro");
});