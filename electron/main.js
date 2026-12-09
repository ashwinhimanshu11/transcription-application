// Electron shell. All it does: start the Python backend as a sidecar, wait for its "ready" line, open a window on it.
// The backend binds to 127.0.0.1 only; no audio or transcript ever leaves the machine.
const { app, BrowserWindow, dialog, ipcMain, shell, Menu, nativeTheme } = require('electron')
const { spawn } = require('child_process')
const path = require('path')
const fs = require('fs')

let backend = null, win = null, quitting = false
const AUDIO = ['wav', 'mp3', 'm4a', 'flac', 'ogg', 'aac']

function backendCommand() {
  const exe = process.platform === 'win32' ? 'gts-backend.exe' : 'gts-backend'
  const packaged = path.join(process.resourcesPath || '', 'backend', exe)
  if (app.isPackaged && fs.existsSync(packaged)) return { cmd: packaged, args: ['--port', '0'], cwd: path.dirname(packaged) }
  // development: run from the project's venv
  const root = path.join(__dirname, '..')
  const py = process.platform === 'win32' ? path.join(root, '.venv', 'Scripts', 'python.exe') : path.join(root, '.venv', 'bin', 'python')
  return { cmd: fs.existsSync(py) ? py : 'python3', args: ['-m', 'app.main', '--port', '0'], cwd: path.join(root, 'backend') }
}

function startBackend() {
  return new Promise((resolve, reject) => {
    const { cmd, args, cwd } = backendCommand()
    backend = spawn(cmd, args, { cwd, env: { ...process.env, PYTHONUNBUFFERED: '1', PYTHONIOENCODING: 'utf-8' }, windowsHide: true })
    let buf = '', done = false
    backend.stdout.on('data', d => {
      buf += d.toString()
      for (const line of buf.split('\n')) {
        try { const m = JSON.parse(line); if (m.event === 'ready' && !done) { done = true; resolve(m.port) } } catch { }
      }
    })
    backend.stderr.on('data', d => console.error('[backend]', d.toString()))
    backend.on('exit', (code, sig) => {
      if (!done) reject(new Error('Backend exited early (code ' + code + ')'))
      else if (!quitting) onBackendDied(code, sig)
    })
    setTimeout(() => { if (!done) reject(new Error('Backend did not start within 60 seconds')) }, 60000)
  })
}

async function waitHealthy(port) {
  for (let i = 0; i < 100; i++) {
    try { const r = await fetch(`http://127.0.0.1:${port}/api/health`); if (r.ok) return } catch { }
    await new Promise(r => setTimeout(r, 300))
  }
  throw new Error('Backend not responding')
}

ipcMain.handle('pickFiles', async () => {
  const r = await dialog.showOpenDialog(win, { properties: ['openFile', 'multiSelections'], filters: [{ name: 'Audio', extensions: AUDIO }] })
  return r.canceled ? [] : r.filePaths
})
ipcMain.handle('pickFolder', async () => {
  const r = await dialog.showOpenDialog(win, { properties: ['openDirectory'] })
  return r.canceled ? null : r.filePaths[0]
})
ipcMain.on('revealFile', (_e, p) => shell.showItemInFolder(p))

// ---- custom title bar window controls (the UI draws the bar; we only act on commands) ----
const winOf = e => BrowserWindow.fromWebContents(e.sender)
ipcMain.on('win:minimize', e => winOf(e)?.minimize())
ipcMain.on('win:toggleMaximize', e => { const w = winOf(e); if (w) w.isMaximized() ? w.unmaximize() : w.maximize() })
ipcMain.on('win:close', e => winOf(e)?.close())
ipcMain.handle('win:isMaximized', e => !!winOf(e)?.isMaximized())

let recovering = false
async function onBackendDied(code, sig) {
  if (recovering || !win) return
  recovering = true
  const r = await dialog.showMessageBox(win, {
    type: 'error', buttons: ['Restart engine', 'Quit'], defaultId: 0, cancelId: 1, title: 'GTS Transcriber',
    message: 'The transcription engine stopped unexpectedly.',
    detail: (sig === 'SIGKILL' ? 'The system ended it, which usually means the computer ran out of memory. ' : '') +
      'Your work is saved. After restarting, choose a smaller model (Small or Medium) for the clip that was processing.',
  })
  if (r.response !== 0) { app.quit(); return }
  try { const port = await startBackend(); await waitHealthy(port); win.loadURL(`http://127.0.0.1:${port}`) }
  catch (e) { dialog.showErrorBox('GTS Transcriber could not restart', String(e.message || e)); app.quit() }
  recovering = false
}

async function createWindow() {
  const mac = process.platform === 'darwin'
  win = new BrowserWindow({
    width: 1400, height: 900, minWidth: 900, minHeight: 600, show: false, title: 'GTS Transcriber',
    frame: mac,                                   // Windows/Linux: fully frameless, UI draws the title bar + controls
    ...(mac ? { titleBarStyle: 'hiddenInset', trafficLightPosition: { x: 14, y: 12 } } : {}),   // macOS: keep native traffic lights
    backgroundColor: nativeTheme.shouldUseDarkColors ? '#14161b' : '#e9ebef',
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true },
  })
  const dark = nativeTheme.shouldUseDarkColors
  win.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(`<body style="margin:0;font:15px system-ui,sans-serif;display:grid;place-items:center;height:100vh;background:${dark ? '#14161b' : '#e9ebef'};color:${dark ? '#8b92a1' : '#677085'};-webkit-app-region:drag">Starting…</body>`))
  win.show()
  win.on('maximize', () => win.webContents.send('win:state', true))
  win.on('unmaximize', () => win.webContents.send('win:state', false))
  try {
    const port = await startBackend(); await waitHealthy(port)
    const origin = `http://127.0.0.1:${port}`
    win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
    win.webContents.on('will-navigate', (e, url) => { if (!url.startsWith(origin)) e.preventDefault() })   // never browse away
    win.loadURL(origin)
  } catch (e) {
    dialog.showErrorBox('GTS Transcriber could not start', String(e.message || e)); app.quit()
  }
}

const lock = app.requestSingleInstanceLock()
if (!lock) app.quit()
else {
  app.on('second-instance', () => { if (win) { if (win.isMinimized()) win.restore(); win.focus() } })
  app.whenReady().then(() => {
    // No native menu bar on Windows/Linux. macOS keeps a minimal one so Cmd+C/V/Z work in text fields.
    Menu.setApplicationMenu(process.platform === 'darwin' ? Menu.buildFromTemplate([{ role: 'appMenu' }, { role: 'editMenu' }, { role: 'windowMenu' }]) : null)
    createWindow()
  })
}
function killBackend() { if (backend && !backend.killed) { try { backend.kill() } catch { } } }
app.on('before-quit', () => { quitting = true; killBackend() }); app.on('window-all-closed', () => { quitting = true; killBackend(); app.quit() })
process.on('exit', killBackend)
