# MicroGlow Relay

**Usa modelos de terceros en Codex y Claude Code.**

Una pasarela local de modelos de IA para Windows. Relay escucha en `127.0.0.1:4141` y
permite que Codex (OpenAI Responses) y Claude Code (Anthropic Messages) lleguen a modelos
de terceros a través de un único punto de entrada local, con fidelidad de protocolo y con
reintentos y conmutación de canal resueltos en segundo plano.

[![Plataforma](https://img.shields.io/badge/platform-Windows%20x64-4a5a68?style=flat-square)](#plataforma-y-requisitos)
[![Licencia](https://img.shields.io/badge/license-Apache--2.0-4a5a68?style=flat-square)](LICENSE)
[![Idiomas](https://img.shields.io/badge/interface-8%20languages-4a5a68?style=flat-square)](#interfaz)
[![Versión](https://img.shields.io/badge/version-1.6-4a5a68?style=flat-square)](CHANGELOG.md)

[![Stars](https://img.shields.io/github/stars/mazda6hk-coder/MicroGlow-Relay?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/stargazers)
[![Descargas](https://img.shields.io/github/downloads/mazda6hk-coder/MicroGlow-Relay/total?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/releases)
[![Última versión](https://img.shields.io/github/v/release/mazda6hk-coder/MicroGlow-Relay?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/releases/latest)

[English](README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [Deutsch](README.de.md) · [日本語](README.ja.md) · [ไทย](README.th.md) · **Español** · [한국어](README.ko.md)

<img src="docs/images/social-preview-1280x640.png" alt="MicroGlow Relay — usa modelos de terceros en Codex y Claude Code" width="100%">

## Por qué Relay

**Una integración que no estorba.** Un interruptor escribe la configuración de Codex y
Claude Code, deja una copia de seguridad antes de escribir, detecta cambios hechos desde
fuera y restaura el cliente al salir. No hace falta editar a mano
`~/.codex/config.toml` ni `~/.claude/settings.json`.

**Las sacudidas se absorben.** Antes de que empiece la respuesta, cada canal se reintenta
(hasta dos intentos; tres para HTTP 500). Si un canal falla, se enfría 60 segundos y Relay
puede cambiar a otro canal, ponderado, siempre que todavía no se haya enviado nada al
cliente. Un flujo ya iniciado nunca se reproduce de nuevo.

**Trip Token.** Dos subtotales independientes, como los cuentakilómetros parciales de un
coche. Cada uno tiene su ámbito (Todos / Codex / Claude), se puede nombrar, su reinicio se
puede deshacer durante 10 segundos y al reiniciar se escribe una entrada en el libro de
viajes. El odómetro total nunca se reinicia.

## Inicio rápido

1. **Instala y arranca Relay.** El instalador de Windows instala en
   `C:\Program Files\MicroGlow Relay` y requiere permisos de administrador. La versión
   portátil se ejecuta desde cualquier carpeta.
2. **Añade un proveedor y modelos.** En la página **Modelos**, introduce la URL base y la
   clave API del proveedor, y añade uno o varios nombres de modelo. No hay modelos
   predefinidos.
3. **Activa la integración del cliente.** En **Clientes / Configuración**, activa Codex y/o
   Claude Code y reinicia el cliente. Relay escribe la configuración y el cliente pasa a usar
   `http://127.0.0.1:4141`.

Cierra Relay desde el menú de la bandeja (no cerrando la ventana) para que la configuración
del cliente se restaure al salir.

## Cómo funciona

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-it-works-dark.png">
  <img alt="Codex y Claude Code se conectan a la pasarela local Relay, que traduce protocolos y reenvía a proveedores en la nube, APIs oficiales o modelos locales" src="docs/images/how-it-works-light.png">
</picture>

**Protocolos de entrada**

| Punto de entrada | Uso |
|---|---|
| `POST /v1/responses` | OpenAI Responses (lo usa Codex) |
| `POST /v1/messages` | Anthropic Messages (lo usa Claude Code) |
| `POST /v1/messages/count_tokens` | Estimación local, sin llamada al upstream |
| `GET /v1/models` | Modelos configurados |
| `GET /health` | Estado y versión, sin token |

**Protocolos de salida:** OpenAI Chat Completions, OpenAI Responses y Anthropic Messages.
Se pueden configurar DeepSeek, Zhipu, Moonshot, SiliconFlow, Ollama, OpenAI, Anthropic y
relés propios.

**Fiel donde importa:** streaming, llamadas a herramientas (incluidas en paralelo), bloques
de razonamiento, entrada de imágenes y campos de caché de prompt se reenvían o traducen
según el upstream. `count_tokens` es una estimación local (caracteres JSON / 4), no el
recuento del proveedor.

## Trip Token

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/trip-token-dark.png">
  <img alt="Subtotales Trip Token A y B con ámbitos Todos, Codex y Claude, más un odómetro total" src="docs/images/trip-token-light.png">
</picture>

- **A y B** son dos subtotales independientes. Cada uno conserva su ámbito
  (Todos / Codex / Claude); cambiar de ámbito cambia la vista, no los datos.
- El tiempo empieza con la primera petición tras un reinicio, no en el momento de pulsar
  reiniciar. Sin peticiones, muestra «sin empezar».
- **Reiniciar** borra solo ese subtotal y se puede deshacer durante 10 segundos. Si no era
  cero, el reinicio queda en el libro de viajes con nombre, ámbito, horas de inicio y fin,
  tokens, número de peticiones y desglose por modelo.
- **El odómetro total nunca se reinicia.** Es el acumulado desde la instalación y no le
  afectan los reinicios de A o B.

Todas las cifras de las capturas son datos de demostración.

## Privacidad y seguridad

- **Sin cuenta.** Relay se ejecuta localmente; los ajustes y los datos de uso se quedan en
  este equipo.
- **Credenciales.** Las claves API y el token de acceso local se cifran con Windows DPAPI
  dentro de los ajustes propios de Relay. Para que Codex y Claude Code se conecten, el token
  local se escribe en texto plano en los archivos de configuración de esos clientes, porque
  su formato exige un token literal.
- **Los cuerpos de petición y respuesta no se guardan.** El registro de uso local guarda
  metadatos: fecha, proveedor, modelo, estado, duración, tokens de entrada/salida y de caché,
  índice de canal y un extracto de error del upstream redactado y truncado a 800 caracteres.
- **El texto de razonamiento se cachea localmente** hasta 7 días (máximo 2000 entradas) para
  que la continuación multiturno siga funcionando. La caché contiene el razonamiento, no el
  resto de la conversación.
- **Acceso local.** La pasarela se enlaza solo a `127.0.0.1`, exige
  `Authorization: Bearer <token>` en todos los puntos salvo `/health` y rechaza peticiones
  con cabecera `Origin`.
- **Las estadísticas anónimas son opcionales y están desactivadas por defecto.** Si las
  aceptas, Relay sube un lote agregado al día al cerrar normalmente. Contiene recuentos y
  totales de tokens por proveedor/modelo: ni prompts, ni respuestas, ni URL del endpoint, ni
  archivos, ni claves. El cliente no envía campo de IP ni código de país. Una conexión de red
  expone necesariamente la dirección de origen al receptor; el servidor de telemetría la usa
  de forma transitoria para inferir el país y no guarda la IP cruda como campo estadístico.
- **Las comprobaciones de actualización están activadas por defecto.** Relay comprueba poco
  después de arrancar y luego como máximo una vez por día natural, contra la API de releases
  de GitHub con respaldo en el sitio del proyecto. Las peticiones de actualización no llevan
  ID de instalación, configuración de modelos, credenciales, contenido de conversación ni
  estadísticas. La nueva versión se descarga y se verifica automáticamente; la instalación
  siempre requiere tu acción. Las comprobaciones son independientes del consentimiento de
  estadísticas.
- **El instalador no está firmado.** Windows puede mostrar un aviso de SmartScreen.
  Comprueba el SHA-256 publicado.

Textos completos: [Política de privacidad](docs/PRIVACY-POLICY.md),
[Acuerdo de usuario](docs/USER-AGREEMENT.md).

## Plataforma y requisitos

- **Windows x64.** El instalador es de 64 bits y requiere permisos de administrador; instala
  en `C:\Program Files\MicroGlow Relay`. La aplicación usa Qt 6.11, que requiere Windows 10
  o posterior.
- **8 idiomas de interfaz:** 简体中文, 繁體中文, English, Deutsch, 日本語, ไทย, Español,
  한국어. El instalador solo está en inglés y chino simplificado.
- **8 pieles:** primavera, verano, otoño e invierno, cada una con paleta de día y de noche.
  Por defecto, primavera de día.
- **Linux (vista previa).** Cada versión incluye un `.deb` y un binario ELF independiente.
  Son compilaciones de vista previa: sin la misma cobertura de pruebas de regresión que
  Windows, y necesitan un llavero del sistema (Secret Service) desbloqueado para guardar las
  claves API. El código publicado aquí es la aplicación de Windows; la compilación de Linux
  procede de un árbol separado que aún no se publica.

## Compilar desde el código fuente

Requisitos: Windows, Python 3.11 o superior.

```powershell
python -m venv work\venv
work\venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-app.txt
work\venv\Scripts\python.exe runapp.py
```

Prueba de humo, pruebas unitarias y empaquetado:

```powershell
work\venv\Scripts\python.exe runapp.py --smoke-test --data-dir work\smoke-data
work\venv\Scripts\python.exe -m unittest discover -s tests -v
.\build-app.ps1
```

`build-app.ps1` compila con PyInstaller onefile; el nombre del archivo sale de `VERSION` en
`src/storage.py` (única fuente de versión). `build-installer.ps1` necesita Inno Setup 6.

Nota: algunas pruebas de UI en `tests/test_ui3.py` tienen aserciones obsoletas y pueden
detener la canalización completa de compilación; es un problema conocido, no una señal sobre
tu cambio.

## Preguntas frecuentes

**¿Relay proporciona modelos o una clave API?**
No. Usas tu propia cuenta de proveedor o un modelo local.

**¿Necesito una cuenta o una suscripción?**
Relay no tiene cuenta propia. Se conecta a los puntos que configures; el uso de esos
servicios sigue sus condiciones.

**¿Por qué no hay ningún modelo al primer arranque?**
No hay preajustes. Añade al menos un proveedor y un modelo en la página Modelos.

**Las peticiones fallan, ¿qué reviso?**
URL base, clave API, saldo y el nombre exacto del modelo. Para el acceso de Claude Code, la
URL base debe ser la raíz del host, sin `/v1`.

**¿Dónde están mis datos?**
La versión instalada usa `%LOCALAPPDATA%\MicroGlow Relay\data`. Desde el código fuente se usa
`data` en la carpeta del proyecto; `--data-dir` lo cambia.

**¿Por qué Windows avisa del instalador?**
Aún no está firmado. Comprueba la suma de verificación publicada.

**¿Se admite Linux?**
Cada versión publica un `.deb` y un ELF de vista previa, pero no alcanzan el nivel de
regresión de Windows y necesitan un llavero Secret Service desbloqueado. Aquí se publica el
código de Windows; el árbol de Linux aún no está en este repositorio.

## Hoja de ruta

Todo esto es un plan, no una versión publicada. Se lista para que nadie confunda un plan con
una función:

- Continuación de sesión entre modelos.
- Pruebas de regresión en Linux y publicación del árbol de Linux en este repositorio.
- Firma de código para el instalador.
- Revisión del empaquetado LGPL (ver `THIRD_PARTY_NOTICES.md`).

## Licencia, marcas y material gráfico

- Código fuente: **Apache License 2.0** — [LICENSE](LICENSE), [NOTICE](NOTICE).
- Ilustraciones de estaciones, arte de pieles, iconos e imágenes promocionales:
  **CC BY-NC-ND 4.0**, licencia separada del código — [ARTWORK-LICENSE.md](ARTWORK-LICENSE.md).
- Los nombres y el logotipo no están licenciados — [TRADEMARKS.md](TRADEMARKS.md).
- Componentes de terceros: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

MicroGlow Relay es un proyecto independiente y no está afiliado, respaldado ni patrocinado
por OpenAI ni Anthropic. «Codex» y «Claude Code» solo describen compatibilidad con el
cliente; no se usan logotipos oficiales.

## Contacto

- Soporte: <support@microglow.com.cn>
- Privacidad: <privacy@microglow.com.cn>
- Seguridad: <security@microglow.com.cn> (ver [SECURITY.md](SECURITY.md))
- Sitio web: <https://www.microglow.com.cn/relay>

[English](README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [Deutsch](README.de.md) · [日本語](README.ja.md) · [ไทย](README.th.md) · **Español** · [한국어](README.ko.md)
