// Measure which elements overflow the viewport at a given width.
// usage: node measure.js <file-url> <width>
const { spawn } = require('child_process');
const ChromeBin = process.env.CHROME;
const url = process.argv[2];
const width = Number(process.argv[3] || 390);
const chrome = spawn(ChromeBin, ['--headless=new', '--disable-gpu', '--remote-debugging-port=9333',
  `--window-size=${width},900`, 'about:blank']);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  await sleep(1200);
  const list = await (await fetch('http://127.0.0.1:9333/json')).json();
  const WebSocket = require('ws');
  const sock = new WebSocket(list[0].webSocketDebuggerUrl);
  let id = 0;
  const pending = {};
  sock.on('message', (d) => {
    const m = JSON.parse(d);
    if (pending[m.id]) { pending[m.id](m.result); delete pending[m.id]; }
  });
  const send = (method, params) => new Promise((r) => { const i = ++id; pending[i] = r; sock.send(JSON.stringify({ id: i, method, params })); });
  await new Promise((r) => sock.on('open', r));
  await send('Page.enable');
  await send('Page.navigate', { url });
  await sleep(1500);
  const expr = `(() => {
    const vw = document.documentElement.clientWidth;
    const wide = [...document.querySelectorAll('body *')]
      .filter((el) => el.getBoundingClientRect().right > vw + 1)
      .map((el) => el.tagName.toLowerCase() + '.' + (typeof el.className === 'string' ? el.className.split(' ')[0] : '') + '@' + Math.round(el.getBoundingClientRect().right));
    return 'vw=' + vw + ' scroll=' + document.documentElement.scrollWidth + ' :: ' + wide.slice(0, 14).join(' | ');
  })()`;
  const res = await send('Runtime.evaluate', { expression: expr, returnByValue: true });
  console.log(res.result.value);
  chrome.kill();
  process.exit(0);
})();
