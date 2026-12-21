# Windows-native host tools — MKW 1.8.0 (917504)

## Portable experimental para el arranque doce

El [arranque once](research/boot-11.md) confirmó 2.049 dibujos antes de un acceso nulo en la consulta de cámara. Falta confirmar el primer fotograma visible. Guardá aparte la carpeta anterior, el instalador y el `game.ini` de 21 parches. El candidato nuevo usa **23 parches y 205 palabras auxiliares** con el mismo identificador de título.

Con el juego cerrado, actualizá juntos el título y su perfil. Creá un NSP nuevo con **Build the title** y usá el `game.ini` de esta versión. El archivo de referencia está en `checkout\build\mkw-runtime\game.ini`. Su destino es `switch/ounce2nx/games/mario-kart-world/game.ini` en la SD. Instalar el NSP es un paso aparte de copiarlo a la tarjeta. Guardá las copias de seguridad fuera del directorio de juegos activos.

Conservá las seis partes en la SD. Usá el paquete de shaders anterior con **Choose a pack**. Generá el título nuevo, seguí los pasos de **Copy packed RomFS** y verificá que la aplicación confirme la copia. Se vuelve a leer la imagen y, si coincide, se reutiliza. La copia del instalador en la tarjeta deja pendiente instalar ese NSP en la consola. Mantené juntos el NSP nuevo y su `game.ini`. No borres las partidas.

La rama incorpora el runtime de main de fa4f812. Extraer el ZIP en una carpeta nueva y conservar la instalación anterior y sus copias de seguridad. Abrir Ounce2NX.exe, seleccionar el perfil existente de Mario Kart World y elegir la carpeta del juego, base o exefs. Si hay varias copias válidas, elegir directamente el exefs deseado. El nombre base o el número del directorio no deciden la versión. El selector usa los cinco identificadores de los módulos y el programa de main.npdm. Si falta la tabla de tamaños en un directorio System/Resource poblado se muestra un aviso. Una tabla de otra versión sin la de 1.8.0 sigue siendo incompatible.

Después de seleccionar el juego, ejecutar Comprobar-MKW.cmd. Comprueba los segmentos, parches y archivos del runtime sin escribir en la tarjeta. El control del inventario se describe abajo. El constructor de shaders para este perfil en Windows solicita las dos ventanas de GlobalMemory y guarda los candidatos HMMA por separado. Los 30 desbordes ordinarios siguen contando como fallos y el constructor comunica el error aunque deje un paquete parcial. No instalar ese paquete como si estuviera completo. Mesh sigue sin activarse. El paquete portable no contiene datos de Nintendo ni claves.

## Copiar la RomFS por partes desde Windows

1. Descargá el artefacto `mkw-917504-windows-portable` de **windows-ci** y extraé los dos ZIP en una carpeta nueva. Conservá la carpeta anterior. Abrí `Ounce2NX.exe` y elegí **Mario Kart World**, actualización **917504**. Indicá el volcado que contiene `base\exefs` y `base\romfs` o elegí directamente ese ExeFS. Usá los archivos originales del juego en la PC.
2. Configurá tus claves locales en **Setup** y generá el título con **Build the title** en esta versión. La aplicación coteja el recibo del NSP con el runtime de la misma compilación. Conservá el identificador de título y las partidas guardadas.
3. Si ya recuperaste los 30 NDSR, usá **Choose a pack** para seleccionar el `shaders.pack` de la carpeta anterior `NDSR\NDSR-experimental-…`. Conservá junto a él `shaders.uam.json`. No hace falta repetir la traducción. Si hay `extract/shaders.tsv` en el directorio de trabajo, se comprueba su cobertura. Si falta, la aplicación compara la huella de los pares de clave y etapa con el inventario revisado de 11.581 entradas. Se comprueban la estructura y la versión del compilador. Esto no demuestra equivalencia en GPU. Dejá los videos originales y **System Default**.
4. Con el juego cerrado, elegí la raíz de la SD en **Console**, por ejemplo `D:\`. En **Games → Mario Kart World → Copy to the console**, pulsá **Copy packed RomFS**. No desconectes la tarjeta mientras la aplicación escribe o verifica. La operación también comprueba ExeFS, configuración, shaders e instalador. El NSP queda en la SD pendiente de instalación. Una copia previa se puede revisar con **Recheck and update**.
5. Esperá el resultado **6 parts and boot files verified on SD** para el inventario estudiado. Este mensaje confirma la comparación con los archivos locales. El primer fotograma y la estabilidad del juego siguen pendientes de evaluar en el hardware.

### Espacio, interrupciones y copias anteriores

El listado estudiado tiene 206.202 archivos. El formato canónico ocupa 23.500.548.960 bytes (21,89 GiB), más el resto de los componentes y el espacio de las copias antiguas. Dejá margen en la SD. Con una unidad montada, la PC necesita hasta 4 GiB libres en la carpeta de trabajo para una parte por vez. USB/MTP puede requerir otra parte temporal adicional. La carpeta `Env` tiene 29.510 archivos con nombres largos. En FAT32 podrían superar el límite de entradas de directorio. El error de permisos por sí solo no confirma la causa.

La portable prepara `updates/917504/romfs-packed-staging` en la SD montada. Cada parte se verifica antes de pasar a la siguiente. Se vuelve a leer el origen antes de escribir los metadatos y activar la imagen. El destino final es `switch/ounce2nx/games/mario-kart-world/updates/917504/romfs/.o2n-packed/`, con `0` a `5`, `manifest.json` y `ready`. La aplicación comprueba el SHA-256 de todas las partes en el destino. Con USB la preparación usa `romfs/.o2n-staging` para permitir el cambio de nombre en la misma carpeta.

Si la copia se corta, repetí el mismo botón. Se regenera el flujo en la PC para comparar los datos y se omite la escritura de las partes completas que coincidan. Una imagen activa válida se reutiliza. Si difiere, se detiene la operación para conservarla. Los archivos sueltos de intentos anteriores se conservan y ocupan espacio. **No borres la carpeta romfs de la SD** porque contiene también la imagen activa. No se permite superponer `movies.pack` ni activar Mesh durante esta prueba.

Las pruebas locales de la interfaz con una tarjeta simulada cubren la ruta de archivos sueltos anterior, un error de permisos en la tercera parte y su reintento, la falta de espacio, los enlaces en la carpeta temporal, el cambio de datos del origen, los bytes corruptos del mismo tamaño, los metadatos dañados y la selección de un paquete recuperado. El control del ZIP en Windows crea una imagen sintética de seis partes y comprueba su reutilización con el intérprete incluido.

## Recuperar una compilación parcial de la portable 4ad8592

1. Cerrá Ounce2NX. Extraé los dos ZIP de la nueva portable en una carpeta nueva, por ejemplo `C:\O2N10`. Mantené la anterior con su carpeta `data`.
2. Para comprobar los 30 candidatos NDSR sin recompilar todo, arrastrá la **carpeta anterior que contiene Ounce2NX.exe y data** sobre `Preparar-NDSR.cmd` de la nueva. Con doble clic lee la carpeta actual. El comando usa las rutas predeterminadas de trabajo y salida. Si personalizaste las rutas, ejecutá desde la carpeta nueva lo siguiente con tus rutas locales.

~~~powershell
.\python\python.exe -I -X utf8 .\checkout\games\mario-kart-world\tools\prepare_ndsr.py "D:\Portable anterior" --work "D:\Trabajo\mario-kart-world\917504" --pack "D:\Paquetes\mario-kart-world\917504\shaders.pack"
~~~

3. Si termina con éxito, imprime la ruta de una copia nueva en `NDSR\NDSR-experimental-...\shaders.pack`. Solo para una prueba experimental, se puede seleccionar esa copia con **Choose a pack**. El comando no modifica el paquete anterior, el perfil ni la SD. Ante un rechazo, conservá el mensaje y revisá `extract/summary.txt`, `build/failed.txt` y `build/hmma-candidates/candidates.json`. Repetir **Continue** con las mismas entradas no cambia el límite de TGSI.
4. **Para el décimo arranque, dejá los videos originales.** La RomFS empaquetada rechaza `movies.pack`. Si el perfil ya tenía uno elegido, usá **Use original movies** para desvincularlo del perfil. No copies un paquete de video a la SD. **Export VP9 offline** sirve para probar la conversión por separado en la PC y guarda los resultados en `offline-video` sin seleccionarlos. Se requiere FFmpeg con libvpx-vp9 y ffprobe. Los videos que exceden el espacio original tienen hasta seis reintentos con menos bitrate y mayor CRF. La calidad puede bajar. Se conserva la resolución elegida, los tiempos y el audio. Si el resultado no cabe o falla la comprobación de lectura, no se publica el nuevo paquete.
5. Usá `Comprobar-MKW.cmd` después de configurar el perfil. Este control por defecto comprueba la carga. La prueba de cobertura se ejecuta con `--graphics --inventory` y la ruta al `extract/shaders.tsv` de la extracción usada.

El control de NDSR exige el mismo conjunto de 30 fallos TGSI de cómputo, los módulos DKSH y enlaces exactos revisados, el compilador del paquete y la cobertura del inventario convencional al releer la copia. Se guarda una única huella agregada de los 30 pares de clave y entrada, ordenados por clave. Un compilador de Windows que produzca bytes distintos queda fuera de esa comprobación. La prueba privada recuperó 11.551 entradas y añadió 30 en una copia local. Los 54 registros omitidos del inventario estudiado (30 Mesh, 24 Task) siguen sin traducción. No se ha probado la ejecución del paquete en GM20B.

En una prueba sintética con VP9 y audio Opus a 30 fps, la conversión a 640 × 360 pasó de 170.583 a 55.033 bytes para un espacio de 59.135, con comprobación de paquetes y duración. Un segundo WebM sintético de 14 segundos con audio, ajustado a los tamaños observados (961.560 bytes de origen y 1.316.457 en caché), dio 943.180 bytes luego de dos reintentos y pasó la verificación. No se dispuso del video original para comprobar su calidad. El traductor y UAM de Windows de 4ad8592, ejecutados bajo Wine, reprodujeron los 30 errores originales y generaron los 30 módulos experimentales con enlaces idénticos a la referencia. El control de cobertura del inventario convencional pasó con la copia separada y el ExeFS revisado. Esto no valida la ejecución en consola.

## Original integration

The original branch point was MKW main at 7ac1d81. The donor is the MIT
snapshot Ounce2NX-windows-native-support.zip, SHA-256
18f49595232b8d1630e7326636e088949df6a155dc254595700ca4147492ac9e
(Ounce2NX contributors; original LICENSE retained). Its host portability
changes were selectively merged into the current MKW files, not applied as
a source-tree replacement. No runtime, guest module, game profile, cave,
shader translator semantics or existing MKW tests were replaced.

- Windows host builder, native x64 NSP tools, uam, MTP/WPD helper, desktop
  GUI and relocatable distribution; Python and .NET runtime in the bundle.
- Existing FTP, directory SD and guarded MKW staging/verification preserved.
- Windows workflow builds ARM64 on a separate devkitPro runner, then uses
  that same commit on Windows for the PE tools and portable ZIP. No WSL
  or installed Python is required on the user's Windows machine.
- The portable checkout includes a source-commit marker and the checked
  runtime receipt under checkout/build/mkw-runtime. This tests consistency,
  not authenticity of a third-party archive.

## Verificación del perfil actual

El SHA-256 del archivo de referencia del arranque doce es `a704752e3adf256a61abc1f29679eabac3052be1b77937b508081065d23ea7f7`. El selector de reloj puede cambiar el archivo generado para la SD. Las comprobaciones del runtime cubren las instrucciones de cámara y de trabajadores, y el tamaño de salida. Una mezcla del perfil anterior y el runtime nuevo debe rechazarse antes de cargar el juego.

## Optional PowerShell preflight

Download the artifact named mkw-917504-windows-portable from the branch's
windows-ci run, unzip it and then extract Ounce2NX-windows-x86_64.zip.
Open PowerShell in the latter extracted folder. The desktop executable is
Ounce2NX.exe. For a command-line preflight of the existing profile, use the following commands.

~~~powershell
cd checkout
$py = "..\python\python.exe"
notepad games\mario-kart-world\local.ini
& $py -I -X utf8 scripts\mkw_first_boot.py --deep --bundle build\mkw-runtime
& $py -I -X utf8 scripts\pack-game.py pack games\mario-kart-world
& $py -I -X utf8 scripts\mkw_first_boot.py --deep --bundle build\mkw-runtime --installer
~~~

Set the existing local ExeFS and optional shader pack paths in local.ini;
the sibling RomFS must match 1.8.0. The packer uses the owner's local
console keyset (O2N_KEYS); do not share it. Use the existing packed RomFS
directory and the guarded SD transfer commands documented in the MKW
profile README, replacing python3 with the bundled interpreter and make
with the explicit preflight/pack commands above. For direct SD access use
the SD drive root as --via; USB uses --via usb and FTP uses --via ftp.
Use check-mkw-first-boot to verify the files on the SD before booting.
Keep the existing title ID and save data. Do not use generic push-game for
the guarded tenth experiment. The graphics inventory is still incomplete;
this release does not certify a visible game frame.
