# Демонстрация сценариев

## Успешный сценарий

1. `GET http://localhost:8000/api/v1/spaces` — список пространств.
2. `GET http://localhost:8000/api/v1/spaces/s1/slots` — слоты.
3. `POST http://localhost:8000/api/v1/bookings` с `Idempotency-Key: 11111111-1111-1111-1111-111111111111`:
   ```json
   {"spaceId":"s1","slotId":"slot-1","userId":"u1"}