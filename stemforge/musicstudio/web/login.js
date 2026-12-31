"use strict";
document.getElementById("login").onsubmit = async e => {
  e.preventDefault();
  const p = document.getElementById("password"), says = document.getElementById("wrong"), b = e.target.querySelector("button");
  b.disabled = true; says.textContent = "";
  try {
    const r = await fetch("/api/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: p.value }) });
    if (r.ok) return location.replace("/");
    says.textContent = (await r.json().catch(() => ({}))).detail || "Something went wrong. Try again.";
  } catch { says.textContent = "The studio can't be reached. Try again in a moment."; }
  b.disabled = false; p.select();
};
