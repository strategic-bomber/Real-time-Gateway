// Пустая строка включает автономную сделку. Для живого API укажите HTTPS-адрес ngrok.
// В браузер попадает весь файл, поэтому секреты здесь не храним.
const pagesApi = ''
const dockerApi = location.origin

export const apiBase = location.hostname.endsWith('.github.io') ? pagesApi : dockerApi
