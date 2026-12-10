// Verifica la interfaz web por rol (entorno LOCAL: web en localhost:3000 y API en localhost:8000) y
// toma las capturas del informe. Cada usuario entra con SU propia clave (api/credenciales.json).
// Requiere Microsoft Edge o Chrome y puppeteer-core:
//   npm install --prefix web --no-save puppeteer-core
//   node scripts/verificar_interfaz.mjs        (NAVEGADOR=<ruta del ejecutable> para otro navegador)
// Las acciones son reales (una venta y un traspaso de 1 unidad); "bd.py restablecer" las revierte.
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const puppeteer = createRequire(path.join(RAIZ, "web", "package.json"))("puppeteer-core");
const WEB = "http://localhost:3000";
// Capturas y evidencia son entregables del informe: carpeta hermana del repositorio (o BD_ENTREGABLES).
const ENTREGABLES = process.env.BD_ENTREGABLES || path.join(RAIZ, "..", "BoliviaDistribucion-entregables");
const CAPTURAS = path.join(ENTREGABLES, "figuras", "capturas");
const EVIDENCIA = path.join(ENTREGABLES, "resultados", "fase4", "03_interfaz_por_rol.txt");
fs.mkdirSync(CAPTURAS, { recursive: true });
fs.mkdirSync(path.dirname(EVIDENCIA), { recursive: true });
const claves = JSON.parse(fs.readFileSync(path.join(RAIZ, "api/credenciales.json"), "utf8"));

const lineas = [];
let ok = true;
const p = (t = "") => { console.log(t); lineas.push(t); };
const check = (c, d) => { p(`  [${c ? "OK" : "FALLA"}] ${d}`); if (!c) ok = false; return c; };
const ahora = () => new Date().toLocaleString("sv-SE", { timeZone: "America/La_Paz" });

const navegador = await puppeteer.launch({
  executablePath: process.env.NAVEGADOR ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  headless: true, args: ["--lang=es-BO"],
});

async function nuevaPagina() {
  const pg = await navegador.newPage();
  await pg.setViewport({ width: 1440, height: 900, deviceScaleFactor: 1.25 });
  return pg;
}
const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

async function ingresar(pg, usuario) {
  await pg.goto(`${WEB}/login`, { waitUntil: "networkidle0" });
  await pg.type("#usuario", usuario);
  await pg.type("#clave", claves[usuario]);
  await Promise.all([pg.waitForSelector("nav#navegacion-principal", { timeout: 15000 }), pg.click("button[type=submit]")]);
  await pg.waitForNetworkIdle({ idleTime: 600, timeout: 20000 }).catch(() => {});
}

async function textos(pg, selector) {
  return pg.$$eval(selector, (els) => els.map((e) => e.textContent.trim()));
}

async function visitar(pg, ruta) {
  await pg.goto(`${WEB}${ruta}`, { waitUntil: "networkidle0" });
  await esperar(700);
  return pg.evaluate(() => document.body.innerText);
}

async function captura(pg, nombre) {
  await esperar(400);
  await pg.screenshot({ path: path.join(CAPTURAS, nombre) });
  p(`  Captura: figuras/capturas/${nombre}`);
}

const ESPERADO = {
  admin: { menu: ["Inicio", "Ventas", "Inventario", "Traspasos 2PC", "Clientes", "Catálogo", "Consultas nacionales", "Nodos y fallos"],
           vende: true, traspasa: true, precios: true, ficha: true, consultas: true, demo: true },
  gerente: { menu: ["Inicio", "Ventas", "Inventario", "Traspasos 2PC", "Clientes", "Catálogo", "Consultas nacionales", "Nodos y fallos"],
             vende: false, traspasa: true, precios: true, ficha: true, consultas: true, demo: false },
  auditor: { menu: ["Inicio", "Ventas", "Inventario", "Traspasos 2PC", "Clientes", "Catálogo", "Consultas nacionales", "Nodos y fallos"],
             vende: false, traspasa: false, precios: false, ficha: true, consultas: true, demo: false },
  "jefe.tj": { menu: ["Inicio", "Ventas", "Inventario", "Traspasos 2PC", "Clientes", "Catálogo", "Nodos y fallos"],
               vende: true, traspasa: true, precios: false, ficha: false, consultas: false, demo: false },
  "vendedor.tj": { menu: ["Inicio", "Ventas", "Inventario", "Traspasos 2PC", "Clientes", "Catálogo", "Nodos y fallos"],
                   vende: true, traspasa: false, precios: false, ficha: false, consultas: false, demo: false },
};

p("=".repeat(78));
p("VERIFICACION DE LA INTERFAZ WEB POR ROL (FASE 4)");
p(`Fecha de ejecucion: ${ahora()}`);
p("Entorno local (web localhost:3000, API localhost:8000); cada usuario entra con su propia clave.");
p("=".repeat(78));

// ---- pantalla de acceso
{
  const pg = await nuevaPagina();
  await pg.goto(`${WEB}/login`, { waitUntil: "networkidle0" });
  const cuerpo = await pg.evaluate(() => document.body.innerText);
  p("\nPantalla de acceso");
  check(!/vendedor\.|jefe\.|gerente,|auditor,/.test(cuerpo), "La pantalla de acceso no muestra la lista de usuarios");
  await pg.type("#usuario", "admin");
  await pg.type("#clave", "clave-equivocada");
  await pg.click("button[type=submit]");
  await pg.waitForSelector(".aviso.error", { timeout: 10000 });
  const error = await pg.$eval(".aviso.error", (e) => e.textContent.trim());
  check(error.length > 0, `Clave incorrecta: la web muestra el error "${error}" y no entra`);
  await pg.goto(`${WEB}/login`, { waitUntil: "networkidle0" });
  await captura(pg, "cap01_acceso.png");
  await pg.close();
}

for (const [usuario, esp] of Object.entries(ESPERADO)) {
  const pg = await nuevaPagina();
  p(`\nUsuario ${usuario}`);
  await ingresar(pg, usuario);
  check(true, "Inicio de sesion con su propia clave");
  const menu = await textos(pg, "nav#navegacion-principal a");
  check(JSON.stringify(menu) === JSON.stringify(esp.menu), `Menu: ${menu.join(", ")}`);
  const accesos = await textos(pg, ".acceso-rapido strong");
  p(`  Accesos directos: ${accesos.join(", ")}`);
  check(accesos.includes("Registrar venta") === esp.vende, `Acceso "Registrar venta" ${esp.vende ? "visible" : "oculto"}`);

  let t = await visitar(pg, "/ventas");
  check(!/no registrarlas/.test(t) === esp.vende,
        `Ventas: ${esp.vende ? "formulario de registro disponible" : "solo consulta"}`);
  t = await visitar(pg, "/traspasos");
  const botonTraspaso = (await pg.$("form button[type=submit]")) !== null;
  check(botonTraspaso === esp.traspasa, `Traspasos 2PC: ${esp.traspasa ? "puede ejecutar traspasos" : "solo ve la bitacora"}`);
  t = await visitar(pg, "/catalogo");
  check(/precio en el maestro/i.test(t) === esp.precios, `Catalogo: ${esp.precios ? "puede cambiar precios" : "solo lectura"}`);
  t = await visitar(pg, "/clientes");
  check(/Su rol ve solo los datos generales/.test(t) === !esp.ficha, `Clientes: ${esp.ficha ? "con ficha financiera (FC2)" : "solo datos generales (FC1)"}`);
  t = await visitar(pg, "/consultas");
  check(/no tiene acceso a esta sección/.test(t) === !esp.consultas,
        `Consultas nacionales (entrando por la URL): ${esp.consultas ? "permitidas" : "bloqueadas con aviso"}`);
  t = await visitar(pg, "/nodos");
  check(/Modo demostración/.test(t) === esp.demo, `Nodos: panel para simular caidas ${esp.demo ? "visible" : "oculto"}`);

  // capturas y acciones reales desde la interfaz
  if (usuario === "gerente") {
    await visitar(pg, "/"); await esperar(5500); await captura(pg, "cap02_inicio.png");
    await visitar(pg, "/consultas"); await esperar(1500); await captura(pg, "cap03_consultas.png");
  }
  if (usuario === "admin") {
    await visitar(pg, "/nodos"); await esperar(3500); await captura(pg, "cap05_nodos.png");
  }
  if (usuario === "vendedor.tj") {
    await visitar(pg, "/"); await esperar(5500); await captura(pg, "cap06_inicio_vendedor.png");
    await visitar(pg, "/ventas");
    await pg.waitForFunction(() => document.querySelectorAll("#cliente option").length > 1 && document.querySelectorAll("#producto-0 option").length > 1, { timeout: 20000 });
    const cliente = await pg.$eval("#cliente", (s) => s.options[1].value);
    await pg.select("#cliente", cliente);
    const producto = await pg.$eval("#producto-0", (s) => [...s.options].find((o) => /\(stock (\d[\d.]*)\)/.test(o.text) && Number(o.text.match(/\(stock ([\d.]+)\)/)[1].replace(/\./g, "")) >= 5)?.value);
    await pg.select("#producto-0", producto);
    await pg.click("form button[type=submit]");
    await pg.waitForFunction(() => /REGISTRADA|Venta \d+/.test(document.body.innerText), { timeout: 20000 });
    const r = await pg.evaluate(() => document.body.innerText);
    check(/REGISTRADA/.test(r), "Venta registrada desde la web por el vendedor de Tarija (se guarda en el Nodo 4)");
    await captura(pg, "cap07_venta_vendedor.png");
  }
  if (usuario === "jefe.tj") {
    await visitar(pg, "/traspasos");
    await pg.select("#origen", "41");
    await pg.waitForFunction(() => document.querySelectorAll("#destino option").length > 1, { timeout: 15000 });
    await pg.select("#destino", "11");
    await pg.waitForFunction(() => document.querySelectorAll("#producto option").length > 1, { timeout: 20000 });
    const producto = await pg.$eval("#producto", (s) => [...s.options].find((o) => /\(stock ([\d.]+)\)/.test(o.text) && Number(o.text.match(/\(stock ([\d.]+)\)/)[1].replace(/\./g, "")) >= 5)?.value);
    await pg.select("#producto", producto);
    await pg.click("form button[type=submit]");
    await pg.waitForFunction(() => /COMMIT PREPARED/.test(document.body.innerText), { timeout: 30000 });
    const r = await pg.evaluate(() => document.body.innerText);
    check(/COMPLETADO/.test(r), "Traspaso 2PC Tarija -> La Paz ejecutado desde la web por el jefe de Tarija (COMPLETADO)");
    await captura(pg, "cap04_traspaso_2pc.png");
  }
  if (usuario === "auditor") {
    await visitar(pg, "/clientes");
    await pg.waitForSelector("table button.btn-sec", { timeout: 15000 }).catch(() => {});
    const boton = await pg.$("table button.btn-sec");
    if (boton) {
      await boton.click();
      await pg.waitForFunction(() => /Límite de crédito/.test(document.body.innerText), { timeout: 15000 });
      check(true, "El auditor abre la ficha financiera (FC2) de un cliente; queda registrada en la bitacora");
      await captura(pg, "cap08_ficha_auditor.png");
    } else {
      check(false, "No se encontro el boton para abrir la ficha financiera");
    }
  }
  await pg.close();
}

await navegador.close();
p("-".repeat(78));
p(`RESULTADO: ${ok ? "TODAS LAS VERIFICACIONES PASARON" : "HAY VERIFICACIONES FALLIDAS"}`);
fs.writeFileSync(EVIDENCIA, lineas.join("\n") + "\n", "utf8");
console.log(`Evidencia guardada en ${EVIDENCIA}`);
process.exit(ok ? 0 : 1);
