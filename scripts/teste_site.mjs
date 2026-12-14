// Abre o site público num Chromium real (desktop e telemóvel), carrega em cada separador,
// guarda erros da consola, capturas de ecrã e uma cópia dos dados das vistas (para testes locais).
import { chromium } from 'playwright';
import fs from 'node:fs';
const URL = process.env.SITE_URL || 'https://archmichael88.github.io/dashboard-turismo-acores/';
const SB = 'https://blmxwnmxcvisrlkzjhlm.supabase.co/rest/v1/';
const KEY = 'sb_publishable_IZNysbYZQ-aNLpdKjsMIJA_yqy1qKTo';
fs.mkdirSync('diag/shots', { recursive: true }); fs.mkdirSync('diag/data', { recursive: true });
for (const v of ['v_kpis', 'v_turismo_mensal', 'v_ilhas', 'v_mercados', 'v_mercados_mensal', 'v_voos', 'v_atualizacao', 'v_kpi_series', 'v_contexto', 'v_habitacao', 'v_populacao', 'v_producao', 'v_sociedade', 'v_visitacao']) {
  const r = await fetch(SB + v + '?select=*', { headers: { apikey: KEY, Authorization: 'Bearer ' + KEY } });
  fs.writeFileSync(`diag/data/${v}.json`, await r.text());
}
const rel = [];
const b = await chromium.launch();
for (const [nome, vp] of [['desktop', { width: 1280, height: 900 }], ['telemovel', { width: 390, height: 844 }]]) {
  const p = await b.newPage({ viewport: vp, deviceScaleFactor: 1 });
  p.on('console', (m) => { if (['error', 'warning'].includes(m.type())) rel.push(`[${nome}] consola ${m.type()}: ${m.text()}`); });
  p.on('pageerror', (e) => rel.push(`[${nome}] pageerror: ${e.message}`));
  p.on('requestfailed', (r) => rel.push(`[${nome}] falhou: ${r.url()} ${r.failure()?.errorText}`));
  await p.goto(URL + '?t=' + Date.now(), { waitUntil: 'networkidle' });
  await p.waitForTimeout(2500);
  for (const tab of ['turismo', 'transportes', 'analise', 'kpi', 'economia', 'habitacao', 'ilha', 'producao', 'sociedade', 'natureza']) {
    await p.click(`.ta-tab[data-tab="${tab}"]`);
    await p.waitForTimeout(800);
    const vis = await p.$$eval('[data-panel]', (ps) => ps.filter((x) => x.offsetParent !== null).map((x) => x.dataset.panel));
    const erros = await p.$$eval('.ta-err', (es) => es.filter((x) => x.offsetParent !== null).map((x) => x.textContent));
    const vazios = await p.$$eval('.dash-skeleton', (es) => es.filter((x) => x.offsetParent !== null).length);
    rel.push(`[${nome}] separador ${tab}: painéis visíveis=${vis.join(',')} erros=${JSON.stringify(erros)} esqueletos=${vazios} largura=${await p.evaluate(() => document.documentElement.scrollWidth)}`);
    await p.screenshot({ path: `diag/shots/${nome}-${tab}.png`, fullPage: true });
  }
  await p.close();
}
await b.close();
fs.writeFileSync('diag/relatorio.txt', rel.join('\n') + '\n');
console.log(rel.join('\n'));
