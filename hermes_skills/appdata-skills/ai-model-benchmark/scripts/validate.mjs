// Mermaid 10.x validator for the smartness harness. Reads a file path OR stdin (arg '-')
// and prints JSON: {parseOk, parseErr, hasType, nodeCount, edgeCount}.
import { JSDOM } from 'jsdom';
const dom = new JSDOM('<!DOCTYPE html><html><body></body></html>');
Object.defineProperty(global, 'window', { value: dom.window, configurable: true });
Object.defineProperty(global, 'document', { value: dom.window.document, configurable: true });
Object.defineProperty(global, 'navigator', { value: dom.window.navigator, configurable: true });
const dpModule = await import('dompurify');
const dpInst = dpModule.default(dom.window);
global.DOMPurify = dpInst;
// Graft the instance methods onto the module default export: mermaid's internal
// static `import DOMPurify from 'dompurify'` binds the factory, not the global,
// so without this it throws "DOMPurify.sanitize is not a function".
for (const k of Object.getOwnPropertyNames(Object.getPrototypeOf(dpInst))) {
  if (k === 'caller' || k === 'callee' || k === 'arguments') continue;
  if (typeof dpInst[k] === 'function') dpModule.default[k] = dpInst[k].bind(dpInst);
}
for (const k of Object.keys(dpInst)) dpModule.default[k] = dpInst[k];
const mermaid = (await import('mermaid')).default;
mermaid.initialize({ startOnLoad: false, securityLevel: 'loose' });
import fs from 'fs';
const file = process.argv[2];
let raw;
if (file === '-') {
  raw = fs.readFileSync(0, 'utf8');
} else {
  raw = fs.readFileSync(file, 'utf8');
}
let text = raw;
const m = raw.match(/<pre[^>]*class="mermaid"[^>]*>([\s\S]*?)<\/pre>/);
if (m) text = m[1].trim();
let parseOk = false, parseErr = '';
try { await mermaid.parse(text); parseOk = true; } catch (e) { parseErr = String(e.message || e); }
// Harness rule: diagram type keyword must be the FIRST non-blank line — mermaid
// tolerates leading %% comments/blank lines, but BROKENMERMAIDTEST counts those
// as broken (case-D / case-F).
const nonBlank = text.split('\n').find((l) => l.trim() !== '');
const firstWord = (nonBlank ?? '').trim().split(/\s+/)[0] ?? '';
const typeSet = ['flowchart','graph','sequenceDiagram','classDiagram','stateDiagram','erDiagram','journey','gantt','pie','mindmap','timeline','gitGraph','block-beta'];
const hasType = typeSet.includes(firstWord);
if (!hasType) { parseErr = parseErr || 'diagram type must be first non-blank line'; }
const nodeCount = (text.match(/[A-Za-z_][A-Za-z0-9_]*\[/g) || []).length;
const edgeCount = (text.match(/-->|--->|---|==>|\.\.\../g) || []).length;
console.log(JSON.stringify({file, parseOk: parseOk && hasType, parseErr: parseErr.slice(0,160), hasType, nodeCount, edgeCount}));
