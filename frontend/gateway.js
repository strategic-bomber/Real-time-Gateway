// ngrok Free требует свой заголовок у браузерных GET. EventSource не позволяет
// добавить его, поэтому для туннеля читаем тот же поток SSE через fetch.
async function readTunnel(url, cursor, signal, receive) {
  const headers = {Accept: 'text/event-stream', 'ngrok-skip-browser-warning': '1'}
  if (cursor) headers['Last-Event-ID'] = cursor
  const response = await fetch(url, {headers, signal})
  if (!response.ok || !response.headers.get('content-type')?.startsWith('text/event-stream')) {
    throw new Error('Нет потока SSE')
  }
  // Gateway отправляет одну строку data на событие. Пакет может оборваться
  // посередине строки или содержать сразу несколько сообщений.
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  while (true) {
    const {value, done} = await reader.read()
    if (done) return
    const lines = (buffer + value).split('\n')
    buffer = lines.pop()
    for (const line of lines) {
      if (line.startsWith('data:') && !signal.aborted) receive(JSON.parse(line.slice(5)))
    }
  }
}

// Сохраняем отдельную позицию каждой подписки. Ручное отключение не стирает её.
export function channel(base, protocol, receive, state) {
  let socket, retry, cursor, key
  const ws = protocol === 'WebSocket'

  function close() {
    clearTimeout(retry)
    if (socket) {
      socket.onclose = socket.onerror = socket.onmessage = socket.onopen = null
      socket.close()
      socket = null
    }
    state(false)
  }

  function open(room, token) {
    close()
    if (key !== room + '/' + token) cursor = null
    key = room + '/' + token
    const url = new URL(ws ? '/ws' : '/sse', base)
    url.searchParams.set('token', token)
    if (ws) {
      url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
      socket = new WebSocket(url)
      socket.onopen = () => socket.send(JSON.stringify({
        action: 'subscribe', room, last_event_id: cursor
      }))
      socket.onclose = e => {
        state(false, e.code)
        if (e.code !== 1008) retry = setTimeout(() => open(room, token), 2000)
      }
    } else if (url.hostname.includes('.ngrok-free.')) {
      url.searchParams.set('room', room)
      const controller = new AbortController()
      socket = {close: () => controller.abort()}
      const reconnect = () => {
        if (controller.signal.aborted) return
        state(false, 'ошибка SSE')
        retry = setTimeout(() => open(room, token), 2500)
      }
      readTunnel(url, cursor, controller.signal, handle).then(reconnect, reconnect)
      return
    } else {
      url.searchParams.set('room', room)
      if (cursor) url.searchParams.set('last_event_id', cursor)
      socket = new EventSource(url)
      socket.onerror = () => {
        state(false, 'ошибка SSE')
        // При обычном разрыве EventSource сам передаст Last-Event-ID.
        if (socket.readyState === EventSource.CLOSED) {
          retry = setTimeout(() => open(room, token), 3000)
        }
      }
    }
    socket.onmessage = message => handle(JSON.parse(message.data))
  }

  function handle(data) {
    if (data.id) cursor = data.id
    if (['ready', 'resync_required'].includes(data.event)) state(true)
    receive(data)
  }
  return {open, close}
}

export function setupLab(base, report) {
  const room = document.querySelector('#room')
  const token = document.querySelector('#token')
  const channels = []
  for (const protocol of ['WebSocket', 'SSE']) {
    const panel = document.createElement('article')
    panel.className = 'panel'
    panel.innerHTML = `
      <div class="heading"><h2>${protocol}</h2><span class="connection">Отключён</span></div>
      <button>Подключиться</button>
      <button>Отключиться</button>
      <pre aria-live="polite"></pre>`
    document.querySelector('.logs').append(panel)
    const [start, stop] = panel.querySelectorAll('button')
    const status = panel.querySelector('span')
    const log = panel.querySelector('pre')
    const connection = channel(base, protocol, event => {
      const line = [new Date(event.timestamp).toLocaleTimeString(), event.event, event.id,
        event.payload === null ? '' : JSON.stringify(event.payload)].join('  ')
      log.textContent = (log.textContent + line + '\n').slice(-20000)
      log.scrollTop = log.scrollHeight
    }, (online, error) => {
      status.classList.toggle('online', online)
      status.textContent = online ? 'Подключён' : error ? 'Нет связи · ' + error : 'Отключён'
    })
    channels.push(connection)
    start.onclick = () => connection.open(room.value.trim(), token.value.trim())
    stop.onclick = connection.close
  }
  for (const input of [room, token]) input.oninput = () => channels.forEach(c => c.close())

  let number = 0
  document.querySelector('#publish').onclick = async () => {
    try {
      const response = await fetch(base + '/api/v1/events', {
        method: 'POST',
        headers: {'Content-Type': 'application/json', Authorization: 'Bearer ' + token.value.trim()},
        body: JSON.stringify({room: room.value.trim(), event: 'order.updated', payload: {number: ++number}})
      })
      if (!response.ok) throw new Error('Для тестовой отправки укажите комнату orders и токен demo.')
    } catch (error) {
      report(error)
    }
  }
}
