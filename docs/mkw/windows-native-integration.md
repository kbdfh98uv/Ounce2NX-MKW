# Windows-native host tools — MKW 1.8.0 (917504)

## Portable para el décimo arranque experimental

La rama incorpora main hasta 691b3e3. Extraer el ZIP en una carpeta nueva y conservar la instalación anterior y sus copias de seguridad. Abrir Ounce2NX.exe, seleccionar el perfil existente de Mario Kart World y elegir la carpeta del juego, base o exefs. Si hay varias copias válidas, elegir directamente el exefs deseado. El nombre base o el número del directorio no deciden la versión. El selector usa los cinco identificadores de los módulos y el programa de main.npdm. Si falta la tabla de tamaños en un directorio System/Resource poblado se muestra un aviso. Una tabla de otra versión sin la de 1.8.0 sigue siendo incompatible.

Después de seleccionar el juego, ejecutar Comprobar-MKW.cmd. Comprueba los segmentos, parches y archivos del runtime sin escribir en la tarjeta. Una advertencia de cobertura incompleta implica que solo puede evaluarse la carga. El constructor de shaders para este perfil en Windows solicita las dos ventanas de GlobalMemory y guarda los candidatos HMMA por separado. Los 30 desbordes ordinarios siguen contando como fallos y el constructor comunica el error aunque deje un paquete parcial. No instalar ese paquete como si estuviera completo. Mesh sigue sin activarse. El paquete portable no contiene datos de Nintendo ni claves.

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
