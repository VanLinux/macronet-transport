# Instalador completo de MacroNet para Windows

## Para estudiantes

1. Descargue `MacroNet-Transport-3.4.1-Windows-x64-Setup.exe` desde Releases.
2. Ejecútelo y siga el asistente. La instalación se realiza para su usuario.
3. Abra **MacroNet Transport** desde su icono en el escritorio o en el menú Inicio.

Incluye Python, las bibliotecas y SUMO. No necesita terminal, Python externo,
SUMO externo ni conexión a Internet para usar los modelos. En microsimulación,
deje vacía la carpeta del motor para detectar automáticamente el SUMO incluido.
La carpeta especificada manualmente tiene prioridad. La instalación no cambia
PATH ni SUMO_HOME y puede coexistir con un SUMO previamente instalado.

Guarde ejercicios `.mnet` y resultados en Documentos u otra carpeta personal.
Los informes `.tex` se suben a Overleaf para obtener PDF. No se incluye LaTeX.
Desinstale desde Configuración → Aplicaciones; los trabajos guardados fuera de
la carpeta de instalación se conservan.

## Actualizar una instalación existente

1. Guarde el ejercicio y cierre todas las ventanas de MacroNet.
2. En Windows, abra Ayuda → Acerca de → **Verificar actualización** antes de
   cerrar si quiere comprobar la disponibilidad de otra versión.
3. Descargue el instalador nuevo desde [Releases](https://github.com/VanLinux/macronet-transport/releases)
   y ejecútelo con su usuario habitual. El mismo instalador sirve para instalación
   limpia y actualización acumulativa. No desinstale la versión anterior.

El asistente conserva AppId y ruta de instalación, actualiza archivos del programa,
iconos, accesos directos y la versión registrada. Desde 3.4.1, la elección de
apariencia se guarda por usuario en Windows. Los proyectos, CSV, informes y
resultados SUMO guardados en carpetas personales quedan fuera de la actualización.
A partir de 3.4.1 se registra un inventario SHA256 de componentes; en versiones
posteriores solo se retiran archivos que ya no forman parte del paquete y cuyo hash
coincide con el anterior. Las versiones históricas no tienen este inventario;
no se realiza una limpieza indiscriminada.

Los nuevos instaladores impiden instalarse sobre una versión superior. Los .exe
históricos ya distribuidos no contienen este control; no vuelva a ejecutarlos
después de actualizar. La consulta de GitHub excluye preliminares y borradores,
requiere el instalador correspondiente y no envía datos del proyecto, no requiere
cuenta ni instala nada. Si falla la red, MacroNet continúa disponible. En Linux,
la actualización continúa mediante Git.

## Comprobación docente en Windows 11

La compilación y las pruebas automáticas se ejecutan en Windows Server 2022 x64.
Esta comprobación no sustituye la prueba final en un equipo Windows 11.

- Instalar primero en el equipo que ya tiene SUMO: dejar vacía la ruta del motor,
  pulsar **Comprobar SUMO** y ejecutar un escenario. En `manifest.json`, los
  comandos deben apuntar a la carpeta `MacroNet Transport/sumo/bin`.
- Repetir en otro equipo sin Python ni SUMO, con Internet desconectado durante
  la instalación y el uso. No debe solicitar descargar dependencias.
- Comprobar las cuatro etapas, Wardrop, tarifas y calibración; guardar y reabrir
  un `.mnet`, exportar matrices e informe `.tex` y compilar el informe en Overleaf.
- Revisar textos, gráficas y diálogos con la escala habitual de pantalla del
  equipo, y verificar el acceso directo y la desinstalación.

El instalador no está firmado digitalmente. Si Windows muestra un
aviso, compruebe su procedencia y el SHA256 publicado; no desactive el antivirus.

## Construcción desde Fedora o Linux

El código y la configuración se editan en Linux. El workflow
`.github/workflows/windows-installer.yml` construye el ejecutable en Windows,
sin necesitar un Windows local para la compilación. Se ejecuta al cambiar código
o configuración en `main`, en las solicitudes de cambios (sin publicación),
o manualmente desde Actions.

El proceso verifica el código, descarga el ZIP oficial de SUMO 1.28.0 con su hash
fijado, congela Python con PyInstaller y genera el asistente con Inno Setup.
Varios runners prueban una instalación limpia y actualizaciones reales desde los
instaladores 3.3.1 preview.3 y preview.4, 3.3.2 y 3.4.0, con rutas predeterminadas
y personalizadas con espacios y acentos. Se comprueban los hashes de los
instaladores históricos y los archivos generados por cada versión, se abre el
ejercicio anterior con el nuevo ejecutable y se verifican registro y accesos
directos. Se comprueba también el rechazo de un retroceso, la conservación de
preferencias y la limpieza selectiva en una reinstalación. Cada runner elimina del
PATH el acceso a Python y SUMO externos y ejecuta el modo de comprobación del
binario instalado. La prueba verifica la versión interna y de Windows, Qt, cuatro
etapas, Wardrop, calibración, el Resumen y la exportación real de su informe ampliado,
Excel/CSV/GraphML/LaTeX, `.mnet`, fuentes y una simulación real de 19 vehículos;
también comprueba el icono de los accesos directos. Finalmente desinstala sin
borrar el ejercicio de prueba.

El artefacto `MacroNet-Windows-completo` contiene instalador y SHA256. Tras superar
todos los trabajos desde `main`, se publica la versión
`windows-v3.4.1`. Los resultados incluyen JSON y capturas del Resumen y la aplicación.
Una publicación existente con el mismo código y archivos se conserva; el proceso
rechaza sustituirla por otro código con el mismo número de versión.

## Construcción manual en Windows

Con Python 3.12 x64 e Inno Setup 6 disponibles, desde la raíz del repositorio:

```powershell
py -3.12 -m venv .venv-build
.\.venv-build\Scripts\python.exe -m pip install -r packaging/windows/requirements-build.txt
.\.venv-build\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv-build\Scripts\python.exe packaging/windows/prepare.py
.\.venv-build\Scripts\python.exe -m PyInstaller --clean --noconfirm packaging/windows/macronet.spec
.\.venv-build\Scripts\python.exe packaging/windows/prepare.py --stage
& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" /DAppVersion=3.4.1 packaging/windows/installer.iss
```

El resultado está en `dist/installer/`. El instalador copia el paquete completo;
no descarga componentes en los equipos de los alumnos. SUMO conserva sus archivos
oficiales. Python/Qt permanecen separados del motor nativo. Las licencias y el
inventario se conservan en `licenses/`; `THIRD_PARTY.txt` indica las fuentes de los
componentes y `sources/MacroNet-source.zip` contiene la fuente exacta de MacroNet.

Cuando SUMO está instalado en una ruta con acentos, MacroNet copia sus esquemas
XSD a la carpeta de ejecución y usa una ruta relativa ASCII para el proceso nativo.
Así conserva la validación XML local sin depender de Internet ni de cambiar el
nombre del usuario de Windows. Los resultados y sus nombres pueden conservar acentos.
