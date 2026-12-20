# Windows-native host tools — MKW 1.8.0 (917504)

## Portable para el décimo arranque experimental

La rama incorpora main hasta 691b3e3. Extraer el ZIP en una carpeta nueva y conservar la instalación anterior y sus copias de seguridad. Abrir Ounce2NX.exe, seleccionar el perfil existente de Mario Kart World y elegir la carpeta del juego, base o exefs. Si hay varias copias válidas, elegir directamente el exefs deseado. El nombre base o el número del directorio no deciden la versión. El selector usa los cinco identificadores de los módulos y el programa de main.npdm. Si falta la tabla de tamaños en un directorio System/Resource poblado se muestra un aviso. Una tabla de otra versión sin la de 1.8.0 sigue siendo incompatible.

Después de seleccionar el juego, ejecutar Comprobar-MKW.cmd. Comprueba los segmentos, parches y archivos del runtime sin escribir en la tarjeta. Una advertencia de cobertura incompleta implica que solo puede evaluarse la carga. El constructor de shaders para este perfil en Windows solicita las dos ventanas de GlobalMemory y guarda los candidatos HMMA por separado. Los 30 desbordes ordinarios siguen contando como fallos y el constructor comunica el error aunque deje un paquete parcial. No instalar ese paquete como si estuviera completo. Mesh sigue sin activarse. El paquete portable no contiene datos de Nintendo ni claves.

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

## Verification performed before publishing

Python compilation and 23 compatibility tests (including synthetic MTP and
portable receipt checks), 5 MKW candidate tests and 25 guarded first-boot
tests pass on the Linux host using verified repository blobs. The original
profile generates 19 patches and 195 cave words, with SHA-256
0149bae8254144cbad5db2dab4a016d7fc5d5eef496d4e62b7fc9ac61363a527.
These are host simulations, not proof of Windows PE compilation or a
real Switch boot. The GitHub Actions run is the binary release gate.
Do not install unverified output; no new physical boot has been performed.

## Windows handoff (only after the CI artifact passes)

Download the artifact named mkw-917504-windows-portable from the branch's
windows-ci run, unzip it and then extract Ounce2NX-windows-x86_64.zip.
Open PowerShell in the latter extracted folder. The desktop executable is
Ounce2NX.exe. For MKW use the guarded commands instead of starting a new
game profile or using generic push-game:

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
