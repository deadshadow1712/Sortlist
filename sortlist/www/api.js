// Relative URLs keep every request inside the current Home Assistant ingress session.
export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function request(path, method, headers, body) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);
  try {
    const response = await fetch('./api/' + path, {
      method, headers, body, cache: 'no-store', signal: controller.signal,
      credentials: 'same-origin', redirect: 'error'
    });
    if (response.status === 304) return null;
    // An ingress denial may be an empty response or an HTML error page.
    if (response.status === 401 || response.status === 403) {
      throw new ApiError(response.status, 'Kein Zugriff. Prüfe deine Anmeldung und öffne Sortlist erneut über Home Assistant.');
    }
    const json = response.headers.get('content-type')?.includes('application/json');
    const data = json ? await response.json() : null;
    if (!response.ok || !json) {
      const problem = typeof data?.detail === 'string' ? data.detail : 'Sortlist ist nicht erreichbar. Bitte öffne die App erneut.';
      throw new ApiError(response.status, problem);
    }
    if (method === 'GET' && path === 'trash') {
      if (!Array.isArray(data?.entries) || !Number.isFinite(data.server_time)) throw new Error('Ungültige Antwort');
      return data;
    }
    const inventory = method === 'GET' ? data : data?.inventory;
    if (!Array.isArray(inventory?.boxes) || !Array.isArray(inventory?.places)
        || !Number.isInteger(inventory.version)) throw new Error('Ungültige Antwort');
    return data;
  } finally {
    clearTimeout(timeout);
  }
}

export function readInventory(version) {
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
