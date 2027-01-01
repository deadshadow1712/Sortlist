// Relative URLs keep every request inside the current Home Assistant ingress session.
import {AccessDenied, mirrored, refreshSource, resolvePhotos} from './mirror.js'

const base = mirrored ? './mirror/api/' : './api/'

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function request(path, method, headers, body) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), /^(backups|export\.)/.test(path) ? 120000 : 15000);
  try {
    const response = await fetch(base + path, {
      method, headers, body, cache: 'no-store', signal: controller.signal,
      credentials: 'same-origin', redirect: 'error'
    });
    if (response.status === 304) return null;
    // An ingress denial may be an empty response or an HTML error page.
    if (response.status === 401 || response.status === 403) {
      throw new ApiError(response.status, 'Kein Zugriff. Prüfe deine Anmeldung und öffne Sortlist erneut über Home Assistant.');
    }
    if (response.ok && response.headers.get('content-type')?.includes('text/csv') &&
        method === 'GET' && ['csv','csv/source'].includes(path)) return response.blob()
    if (response.ok && method === 'GET' && path.startsWith('export.') &&
        response.headers.get('content-type')?.includes(reportTypes[path.slice(7)])) return response.blob()
    const json = response.headers.get('content-type')?.includes('application/json');
    const data = json ? await response.json() : null;
    if (!response.ok || !json) {
      const problem = typeof data?.detail === 'string' ? data.detail : 'Sortlist ist nicht erreichbar. Bitte öffne die App erneut.';
      const error = new ApiError(response.status, problem)
      if (path === 'source' && response.status === 409) {
        error.reconnect = Number(response.headers.get('X-Sortlist-Reconnect'))
      }
      throw error
    }
    if (method === 'GET' && path === 'trash') {
      if (!Array.isArray(data?.entries) || !Number.isFinite(data.server_time)) throw new Error('Ungültige Antwort');
      return data;
    }
    if (method === 'GET' && path.endsWith('/markers') &&
        Array.isArray(data?.markers) && Number.isSafeInteger(data.version)) return data
    if (path === 'backups' && Array.isArray(data?.entries)) return data
    if (path === 'csv/preview' && Number.isSafeInteger(data?.version)) return data
    const inventory = method === 'GET' || path === 'source' || path === 'reconnect' ? data : data?.inventory;
    if (!Array.isArray(inventory?.boxes) || !Array.isArray(inventory?.places)
        || !Number.isInteger(inventory.version)) throw new Error('Ungültige Antwort');
    resolvePhotos(inventory)
    return data;
  } finally {
    clearTimeout(timeout);
  }
}

export const reconnectSource = version => sync(true, version)
async function sync(force, reconnect) {
  try {
    const headers = {'Content-Type':'application/json'}
    if (reconnect) headers['If-Match'] = '"'+reconnect+'"'
    return await refreshSource(data => request(reconnect ? 'reconnect' : 'source', 'POST',
      headers, JSON.stringify(data)), force)
  } catch (error) {
    if (error instanceof AccessDenied) {
      throw new ApiError(403, 'Kein Zugriff. Öffne beide Sortlist-Apps als Administrator über Home Assistant.')
    }
    throw error
  }
}

export async function readInventory(version) {
  if (mirrored) {
    const current = await sync(false)
    if (current) return current
    try {
      return await request('inventory', 'GET', version == null ? {} : {'If-None-Match':'"'+version+'"'})
    } catch (error) {
      // The test service may have restarted while this tab stayed open.
      if (error.status === 428) return sync(true)
      throw error
    }
  }
  return request('inventory', 'GET', version == null ? {} : {'If-None-Match': '"' + version + '"'});
}

export function readTrash() {
  return request('trash', 'GET', {});
}

export function writeInventory(method, path, body, rev) {
  const headers = {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (rev != null) headers['If-Match'] = '"' + rev + '"';
  return request(path, method, headers, JSON.stringify(body));
}

export const readMarkers = id => request('boxes/' + encodeURIComponent(id) + '/markers', 'GET', {})
export const downloadCsv = () => request('csv', 'GET', {})
export async function downloadSource() {
  if (!mirrored) throw new Error()
  await sync(true)
  return request('csv/source', 'GET', {})
}
export const previewCsv = file => request('csv/preview', 'POST', {'Content-Type':'text/csv'}, file)
export const importCsv = (file, version) => request('csv/import', 'POST',
  {'Content-Type':'text/csv','If-Match':'"'+version+'"'}, file)

const reportTypes = {pdf:'application/pdf', xlsx:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}
export const downloadReport = format => request('export.' + format, 'GET', {})
export const listBackups = () => request('backups', 'GET', {})
export const createBackup = () => request('backups', 'POST', {'Content-Type':'application/json'}, '{}')
export const backupLink = id => base + 'backups/' + encodeURIComponent(id)
export const restoreBackup = (id, version) => writeInventory('POST',
  'backups/' + encodeURIComponent(id) + '/restore', {confirm:true}, version)
