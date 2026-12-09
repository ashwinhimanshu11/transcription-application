const { contextBridge, ipcRenderer } = require('electron')
contextBridge.exposeInMainWorld('gts', {
  platform: process.platform,
  pickFiles: () => ipcRenderer.invoke('pickFiles'),
  pickFolder: () => ipcRenderer.invoke('pickFolder'),
  revealFile: p => ipcRenderer.send('revealFile', p),
  win: {
    minimize: () => ipcRenderer.send('win:minimize'),
    toggleMaximize: () => ipcRenderer.send('win:toggleMaximize'),
    close: () => ipcRenderer.send('win:close'),
    isMaximized: () => ipcRenderer.invoke('win:isMaximized'),
    onState: cb => { const h = (_e, m) => cb(m); ipcRenderer.on('win:state', h); return () => ipcRenderer.removeListener('win:state', h) },
  },
})
