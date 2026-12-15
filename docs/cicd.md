# CI/CD пайплайн

## Выбор платформы

Выбран **GitHub Actions**, потому что:
- репозиторий уже на GitHub (или будет запушен туда);
- не требует отдельного сервера и настройки runner;
- поддерживает матричные стратегии для параллельной проверки сервисов;
- имеет встроенное хранилище секретов (`secrets.GITHUB_TOKEN`).

## Этапы пайплайна

| Этап | Что делает | Для каких сервисов |
|------|-----------|-------------------|
| Checkout | Клонирует репозиторий | все |
| Setup Python | Устанавливает Python 3.11 + кэш pip | все |
| Install | Ставит fastapi, uvicorn, httpx, pytest | все |
| Lint | `python -m compileall` — проверка синтаксиса | все |
| Test | `pytest` — unit-тесты | все |
| Docker build | Собирает образ из корневого Dockerfile | все |
| Publish | Логин в GHCR + push образа | booking |

## Триггеры

- `push` в `main` — полный пайплайн + публикация образа `booking`.
- `pull_request` в `main` — только проверки и сборка, без публикации.

## Секреты

`secrets.GITHUB_TOKEN` — встроенный токен GitHub Actions, доступен автоматически.
В коде и в YAML не хранится. Для GHCR используется `permissions: packages: write`.

## Как проверить локально

Пайплайн — это YAML-файл. Локально можно проверить:
1. Синтаксис YAML: `python -c "import yaml; yaml.safe_load(open('.github/workflows/ci.yml'))"`
2. Сборку Docker: `docker build -t test .`
3. Тесты: `pytest services/ -q`

## Демонстрация

- Успешный прогон: скриншот вкладки Actions с зелёными галочками.
- Неуспешный прогон: если добавить в тест `assert False`, пайплайн упадёт на этапе Test.