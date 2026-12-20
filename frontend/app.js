import {readDemo, resetDemo, demoAction, labels} from './demo.js'
import {channel, setupLab} from './gateway.js'

const $ = id => document.getElementById(id)
const onPages = location.hostname.endsWith('.github.io')
const role = new URLSearchParams(location.search).get('role') === 'manager' ? 'manager' : 'client'
const manager = role === 'manager'
const user = role + '-001'
const room = 'deal-001'
const storageKey = 'real-time-gateway:server'
const base = localStorage.getItem(storageKey) ?? (onPages ? '' : location.origin)
const demo = !base
const pending = new Map()
let deal, noticeTimer

function report(error) {
  $('notice').textContent = error.message === 'Failed to fetch'
    ? 'Сервер недоступен. Проверьте подключение или выберите автономное демо.' : error.message
  $('notice').hidden = false
  clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => $('notice').hidden = true, 6000)
}

function setMode(address) {
  localStorage.setItem(storageKey, address)
  location.reload()
}

$('mode').textContent = (demo ? 'Автономное демо' : base === location.origin ? 'Docker' : 'ngrok') + ' ⌄'
$('mode').onclick = () => $('settings').showModal()
document.querySelector('.close').onclick = () => $('settings').close()
$('offline').onclick = () => setMode('')
$('local').hidden = onPages
$('local').onclick = () => setMode(location.origin)
$('reset').hidden = !demo
$('reset').onclick = () => {
  if (confirm('Удалить изменения и сообщения только в автономном демо?')) {
    resetDemo()
    location.reload()
  }
}
if (base && base !== location.origin) $('endpoint').value = base
$('connect').onsubmit = async event => {
  event.preventDefault()
  try {
    const url = new URL($('endpoint').value)
    if (url.protocol !== 'https:' || !/^[a-z0-9-]+\.ngrok-free\.(app|dev)$/.test(url.hostname)) {
      throw new Error('Укажите HTTPS-адрес бесплатного домена ngrok.')
    }
    const response = await fetch(url.origin + '/ping', {
      headers: {'ngrok-skip-browser-warning': '1'}, signal: AbortSignal.timeout(6000)
    })
    if (!response.ok || (await response.json()).message !== 'pong') throw new Error()
    setMode(url.origin)
  } catch (error) {
    $('connectError').textContent = error.message.startsWith('Укажите')
      ? error.message : 'Gateway не ответил. Проверьте адрес и доступность туннеля.'
  }
}

for (const name of ['client', 'manager']) {
  $(name).setAttribute('aria-pressed', role === name)
  $(name).onclick = () => {
    if (name === role) return
    if (pending.size) return report(new Error('Дождитесь сохранения полей.'))
    location.search = '?role=' + name
  }
}
$('other').href = '?role=' + (manager ? 'client' : 'manager')
$('other').textContent = 'Открыть окно ' + (manager ? 'клиента' : 'менеджера') + ' ↗'
$('dealTab').onclick = () => switchTab(false)
$('labTab').onclick = () => demo ? $('settings').showModal() : switchTab(true)
function switchTab(lab) {
  $('dealTab').setAttribute('aria-pressed', !lab)
  $('labTab').setAttribute('aria-pressed', lab)
  $('workspace').hidden = lab
  $('lab').hidden = !lab
}

async function request(path, method = 'GET', body) {
  const headers = {'X-User-ID': user}
  if (base.includes('.ngrok-free.')) headers['ngrok-skip-browser-warning'] = '1'
  if (body && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(body)
  }
  const response = await fetch(base + path, {method, headers, body})
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail
    throw new Error(typeof detail === 'string' ? detail : 'Ошибка запроса ' + response.status)
  }
  return response
}

// Снимок из БД остаётся источником истины. Поздний ответ не заменяет более свежий.
let revision = 0
async function refresh() {
  const current = ++revision
  try {
    const data = demo ? readDemo() : await (await request('/deals/' + room)).json()
    if (current !== revision) return
    deal = data
    render()
  } catch (error) {
    if (current === revision) report(error)
  }
}

async function change(path, body, file) {
  if (demo) {
    await demoAction(role, path, body, file)
  } else {
    if (file) {
      const form = new FormData()
      form.append('files', file)
      const files = await (await request('/deals/' + room + '/attachments', 'POST', form)).json()
      body.attachment_ids = files.map(item => item.id)
    }
    await request('/deals/' + room + path, path.startsWith('/fields/') ? 'PATCH' : 'POST', body)
  }
  await refresh()
}

function buildField(name) {
  const row = document.createElement('div')
  row.className = 'field'
  row.innerHTML = `<label><span></span><input></label><small></small>
    <div class="review">
      <button aria-label="Подтвердить" title="Подтвердить">✓</button>
      <button aria-label="На исправление" title="На исправление">↩</button>
    </div>`
  row.querySelector('span').textContent = labels[name] || name
  const input = row.querySelector('input')
  input.oninput = () => {
    clearTimeout(pending.get(name))
    row.querySelector('small').textContent = 'Сохраняем…'
    const timer = setTimeout(async () => {
      try {
        await change('/fields/' + name, {value: input.value})
      } catch (error) {
        report(error)
        await refresh()
      } finally {
        if (pending.get(name) === timer) {
          pending.delete(name)
          render()
        }
      }
    }, 3000)
    pending.set(name, timer)
  }
  const [yes, no] = row.querySelectorAll('button')
  for (const [button, status] of [[yes, 'approved'], [no, 'changes_requested']]) {
    button.setAttribute('aria-label', button.title + ' · ' + labels[name])
    button.onclick = async () => {
      yes.disabled = no.disabled = true
      try {
        await change('/fields/' + name + '/status', {status})
      } catch (error) {
        report(error)
        await refresh()
      }
    }
  }
  $('fields').append(row)
  return row
}

const rows = new Map()
function render() {
  const values = Object.fromEntries(deal.fields.map(f => [f.name, f.value]))
  $('title').textContent = [values.brand, values.model].filter(Boolean).join(' ') || 'Автомобиль'
  const open = deal.status === 'in_progress'
  const received = deal.status === 'received'
  const approved = deal.fields.filter(f => f.status === 'approved').length
  const ready = approved === deal.fields.length && deal.fields.every(f => f.value?.trim())
  $('count').textContent = approved + ' из ' + deal.fields.length
  $('progress').max = deal.fields.length
  $('progress').value = approved
  $('status').textContent = received ? 'На складе' : !open ? 'Выкуп завершён' : ready ? 'Проверено' : 'На проверке'
  const step = received ? 3 : !open ? 2 : ready ? 1 : 0
  document.querySelectorAll('.steps li').forEach((item, index) => {
    item.className = index < step ? 'done' : index === step ? 'active' : ''
  })

  // SQLite может вернуть строки в порядке индекса. В обеих ролях порядок один.
  const order = Object.keys(labels)
  deal.fields.sort((a, b) => order.indexOf(a.name) - order.indexOf(b.name))
  for (const field of deal.fields) {
    const {name, status, value} = field
    if (!rows.has(name)) rows.set(name, buildField(name))
    const row = rows.get(name)
    const input = row.querySelector('input')
    row.dataset.status = status
    input.readOnly = manager || !open || status === 'approved'
    if (!pending.has(name)) {
      input.value = value ?? ''
      row.querySelector('small').textContent = {
        approved: '✓', pending: 'Проверка', changes_requested: 'Исправить'
      }[status]
    }
    const review = manager && open && status === 'pending'
    row.querySelector('.review').hidden = !review
    row.querySelector('small').hidden = review
    const [yes, no] = row.querySelectorAll('button')
    yes.disabled = !value?.trim()
    no.disabled = false
  }
  $('tip').textContent = received ? 'Автомобиль принят на склад.' :
    !open ? 'Осталось принять автомобиль на склад.' :
    ready ? 'Все данные подтверждены.' :
    manager ? '✓ Подтвердить · ↩ Вернуть на исправление' : 'Автосохранение через 3 секунды после ввода'
  $('finish').hidden = received || (manager ? open : !open)
  $('finish').textContent = manager ? 'Принять на склад' : 'Завершить выкуп'
  $('finish').disabled = manager ? open || received : !ready || !open
  $('chatForm').hidden = !open
  renderMessages()
}

$('finish').onclick = async () => {
  $('finish').disabled = true
  try {
    await change(manager ? '/receive' : '/complete')
  } catch (error) {
    report(error)
    await refresh()
  }
}

async function download(file) {
  const link = document.createElement('a')
  link.download = file.filename
  if (demo) {
    if (!file.download_url.startsWith('data:')) return
    link.href = file.download_url
  } else {
    link.href = URL.createObjectURL(await (await request(file.download_url)).blob())
  }
  link.click()
  if (!demo) setTimeout(() => URL.revokeObjectURL(link.href), 5000)
}

function renderMessages() {
  const list = $('messages')
  const nearBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 60
  const first = !list.children.length || list.querySelector('.empty')
  list.replaceChildren()
  if (!deal.messages.length) {
    list.innerHTML = `<div class="empty">
      <svg width="48" height="48" viewBox="0 0 48 48"><path d="M12 32H9a5 5 0 0 1-5-5V11a5 5 0 0 1 5-5h22a5 5 0 0 1 5 5v4M11 14h12M11 21h5"/>
      <path d="M21 19h18a5 5 0 0 1 5 5v10a5 5 0 0 1-5 5v5l-8-5H21a5 5 0 0 1-5-5V24a5 5 0 0 1 5-5Z"/><path d="M24 29h.1m6 0h.1m6 0h.1"/></svg>
      <strong>Начните диалог</strong>Здесь можно уточнить детали сделки и обменяться документами</div>`
  }
  for (const message of deal.messages) {
    const item = document.createElement('div')
    const mine = message.sender_id === user
    const system = message.sender_id === 'system'
    item.className = system ? 'system' : mine ? 'bubble mine' : 'bubble'
    let text = message.text || ''
    if (system) text = text.replace(/Manager requested changes to field: (.+)/,
      (_, key) => 'Нужно исправить поле «' + (labels[key] || key) + '»')
    item.textContent = text
    for (const file of message.attachments) {
      const button = document.createElement('button')
      button.textContent = '↓ ' + file.filename
      button.onclick = () => download(file).catch(report)
      item.append(button)
    }
    if (!system) {
      const time = document.createElement('time')
      const date = message.created_at
      time.textContent = new Date(date.endsWith('Z') || date.includes('+') ? date : date + 'Z')
        .toLocaleTimeString('ru', {hour:'2-digit', minute:'2-digit'})
      item.append(time)
    }
    list.append(item)
  }
  if (nearBottom || first) list.scrollTop = list.scrollHeight
}

$('attach').onclick = () => $('file').click()
$('file').onchange = () => {
  const file = $('file').files[0]
  $('draft').hidden = !file
  $('draft').firstElementChild.textContent = file?.name || ''
}
$('draft').querySelector('button').onclick = () => {
  $('file').value = ''
  $('file').onchange()
}
$('chatForm').onsubmit = async event => {
  event.preventDefault()
  const text = $('text').value.trim()
  const file = $('file').files[0]
  if (!text && !file) return
  $('send').disabled = $('text').disabled = $('attach').disabled = true
  try {
    await change('/messages', {text}, file)
    $('chatForm').reset()
    $('file').onchange()
    $('messages').scrollTop = $('messages').scrollHeight
  } catch (error) {
    report(error)
  } finally {
    $('send').disabled = $('text').disabled = $('attach').disabled = false
    $('text').focus()
  }
}

if (demo) {
  $('wsState').hidden = $('sseState').hidden = true
  window.addEventListener('storage', () => refresh())
} else {
  setupLab(base, report)
  for (const protocol of ['WebSocket', 'SSE']) {
    const ws = protocol === 'WebSocket'
    const badge = $(ws ? 'wsState' : 'sseState')
    const stream = channel(base, protocol, data => {
      // Оба потока видят все события. Каждый тип обрабатывает один канал.
      if (data.event === 'ready' || data.event === 'resync_required') return refresh()
      if (ws && data.event === 'message.created') refresh()
      if (!ws && data.event !== 'message.created') refresh()
    }, online => {
      badge.classList.toggle('online', online)
      badge.textContent = protocol + (online ? '' : ' · нет связи')
    })
    stream.open(room, user)
  }
}
refresh()
