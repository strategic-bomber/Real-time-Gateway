// Автономное демо на Pages. Две вкладки одного браузера делят одну сделку.
const key = 'realtime-gateway:deal-001:v1'
export const labels = {
  brand: 'Марка', model: 'Модель', year: 'Год выпуска', horsePower: 'Мощность, л. с.',
  engineVolume: 'Объём двигателя, л', paintColor: 'Цвет', mileage: 'Пробег, км',
  vin: 'VIN', ownerName: 'Владелец', price: 'Цена, ₽',
}

function save(deal) {
  try {
    localStorage.setItem(key, JSON.stringify(deal))
  } catch {
    throw new Error('Не удалось сохранить демо. Проверьте доступ к хранилищу браузера или сбросьте сделку.')
  }
}

export function resetDemo() {
  const values = {
    brand: 'Toyota', model: 'Camry', year: '2020', horsePower: '150', engineVolume: '2.0',
    paintColor: 'Синий', mileage: '75000', vin: 'JTNB11HK303123456', ownerName: 'Иван Примеров', price: '2500000',
  }
  const deal = {
    id: 'deal-001', status: 'in_progress', created_at: new Date().toISOString(), messages: [],
    participants: ['client', 'manager'].map(role => ({ role, user_id: role + '-001' })),
    fields: Object.entries(values).map(([name, value]) => ({
      name, value, status: name === 'brand' ? 'pending' : 'approved',
    })),
  }
  save(deal)
  return deal
}

export function readDemo() {
  return JSON.parse(localStorage.getItem(key)) ?? resetDemo()
}

function readFile(file) {
  if (!['image/jpeg', 'image/png', 'image/webp', 'application/pdf'].includes(file.type))
    throw new Error('Выберите JPEG, PNG, WebP или PDF.')
  if (file.size > 1024 * 1024) throw new Error('В автономном демо размер файла ограничен 1 МБ.')
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(new Error('Не удалось прочитать файл.'))
    reader.readAsDataURL(file)
  })
}

export async function demoAction(role, path, body = {}, file) {
  // Пока читается файл, в другой вкладке могли изменить сделку.
  const url = file && path === '/messages' ? await readFile(file) : null
  const deal = readDemo()
  function requireRole(expected) {
    if (role !== expected) throw new Error('Действие недоступно для вашей роли.')
  }
  function message(sender_id, text, attachments = []) {
    const id = deal.messages.length + 1
    deal.messages.push({ id, sender_id, text, created_at: new Date().toISOString(), attachments })
  }

  if (path === '/receive') {
    requireRole('manager')
    if (deal.status !== 'completed') throw new Error('Принять можно только завершённую сделку.')
    deal.status = 'received'
  } else if (deal.status !== 'in_progress') {
    throw new Error('Сделка уже завершена.')
  } else if (path === '/complete') {
    requireRole('client')
    if (deal.fields.some(field => !field.value.trim() || field.status !== 'approved'))
      throw new Error('Заполните и подтвердите все поля.')
    deal.status = 'completed'
  } else if (path === '/messages') {
    if (!deal.participants.some(person => person.role === role)) throw new Error('Нет доступа к чату.')
    if (typeof body.text !== 'string' || (!body.text.trim() && !url)) throw new Error('Введите текст или добавьте файл.')
    const id = deal.messages.length + 1
    message(role + '-001', body.text, url ? [{ id, filename: file.name, download_url: url }] : [])
  } else {
    const match = path.match(/^\/fields\/(\w+)(\/status)?$/)
    const field = deal.fields.find(item => item.name === match?.[1])
    if (!field) throw new Error('Поле не найдено.')
    if (field.status === 'approved') throw new Error('Поле уже подтверждено.')
    if (match[2]) {
      requireRole('manager')
      if (!['approved', 'changes_requested'].includes(body.status)) throw new Error('Неизвестный статус.')
      field.status = body.status
      if (body.status === 'changes_requested')
        message('system', `Менеджер просит исправить поле «${labels[field.name]}».`)
    } else {
      requireRole('client')
      if (typeof body.value !== 'string') throw new Error('Введите значение поля.')
      field.value = body.value
      field.status = 'pending'
    }
  }
  save(deal)
}
