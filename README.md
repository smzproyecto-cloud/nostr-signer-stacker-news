# Firmante Nostr para Stacker News

Prototipo en Python del flujo NIP-46 iniciado por el firmante. Usa una identidad de prueba.

## Ejecutar en Windows

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe signer.py generate
.\.venv\Scripts\python.exe signer.py serve
```

Usa `import` en lugar de `generate` para cargar una clave de prueba existente en formato nsec o hexadecimal. La entrada queda oculta en la terminal. Usa `serve --relay wss://...` para indicar otro relay.

Abre [el registro de Stacker News](https://stacker.news/signup?callbackUrl=https%3A%2F%2Fstacker.news%2F&type=nostr), elige Nostr y usa el enlace bunker mostrado por el firmante. Deja la terminal abierta hasta que se abra la sesión. Cada arranque genera un enlace nuevo.

## Supuestos y decisiones

- Un usuario, una identidad persistente, un cliente y un relay por ejecución. El secreto de vinculación queda asociado al primer cliente autenticado.
- El archivo local `.nostr-key` guarda la clave de prueba sin cifrado en reposo y está excluido por Git. El firmante usa otra clave efímera para cifrar y firmar los mensajes del protocolo.
- La implementación maneja la vinculación, la autorización y el intercambio NIP-46. El SDK se encarga de la criptografía. Las respuestas usan NIP-44 o NIP-04 según el formato de la solicitud para facilitar la compatibilidad con clientes antiguos.
- El firmante limita las firmas de la identidad a eventos de autenticación de tipo 27235. El tipo del evento por sí solo permite usos de autenticación fuera de Stacker News, por eso se usa una identidad dedicada a la prueba.
- La terminal permite verificar qué solicitudes fueron atendidas. Evita publicar el enlace de conexión y el archivo de clave.

[NIP-46](https://github.com/nostr-protocol/nips/blob/master/46.md) · [Integración de Stacker News](https://github.com/stackernews/stacker.news/pull/1636)

## Prueba de inicio de sesión

El 4 de diciembre de 2026, Stacker News avanzó desde el formulario Nostr a la configuración inicial de la cuenta usando este firmante con Primal. La terminal registró `connect`, `get_public_key` y `sign_event`. La pantalla de configuración de Lightning sirve como punto final de la demostración.

La versión de NDK usada por Stacker News envía un primer parámetro vacío al conectar si el enlace no incluye la clave pública del usuario. El firmante acepta esa variante y exige el secreto de vinculación. Primal es el relay predeterminado porque el intento con Damus recibió un rechazo por límite de frecuencia.
