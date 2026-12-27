# Mario Kart World 1.8.0 en Switch V1, arranque once

> [!NOTE]
> **Registro histórico — proyecto discontinuado (2026-12-27).** Este documento conserva la evidencia y las limitaciones de su momento; las tareas pendientes no son planes activos. Véase el [estado final del proyecto](../final-status.md).

La consola ejecutó el runtime `7fb47c1b950c3aad` con los cinco módulos de la actualización 917504, 21 parches y 195 palabras auxiliares. El último registro termina en una consulta de la cámara USB. **Sigue sin confirmarse un fotograma presentado por el juego.** El contador inicial incluye el fondo negro del runtime. Se registraron pausas de 15 y 75 segundos sin otra presentación.

## Qué cambió en la consola

La columna anterior corresponde a la ejecución de `prev.log` que acompañaba a este registro. Usó el mismo runtime que el [arranque diez](boot-10.md), pero su parada fue distinta.

| Medida | Anterior, `88feb08ccf1597ba` | Actual, `7fb47c1b950c3aad` |
| --- | --- | --- |
| Cola 1 en el envío 128 | 882 dibujos, 370 errores acumulados de deko3d | 897 dibujos, 0 errores acumulados de deko3d |
| Última muestra de esa cola | Envío 128 | Envío 512, 339.363 registros, 2.049 dibujos, 0 omitidos contabilizados, 0 errores de deko3d |
| Pool 2 de salida | 95 MiB | 11 MiB, tres imágenes de 1280×720 |
| Pool 14 de 285 MiB | 285 MiB mapeados | 17 MiB mapeados |
| Memoria recuperada y libre al final | 96 MiB en 12 pasadas, 59 MiB libres | 132 MiB en 28 pasadas, 70 MiB libres, mínimo observado de 68 MiB |
| Hilos | 91/96 máximo muestreado, 94 creaciones, 93 inicios | Mismos valores, cero fallos de creación o inicio en el registro |
| Parada | Lectura de RomFS con resultado 0xd401, luego svcBreak | Aborto de datos en MAIN+0x25a6ac, hilo 2606 |

Los dos pools suman 352 MiB menos en esas muestras. Las ejecuciones se detuvieron en puntos diferentes. No se puede deducir una reducción equivalente del pico total ni descartar un futuro límite de hilos.

Se montaron las seis partes de la RomFS de 23.500.548.960 bytes y se indexaron 11.581 shaders. Las seis claves guardadas coinciden con tres shaders de vértices y tres de fragmentos del inventario local. El último contador periódico de cargas informó cuatro, sin ausencias ni exceso de memoria temporal en esa muestra. No hay validación en Maxwell de los 30 NDSR, mesh o task a partir de esos datos.

## Por qué se desreferenció cero

Se cotejaron el registro, los índices, la decompilación y el texto ejecutable de MAIN con Build ID `d00e4f399e411d0613aa8d26b1c02fef00000000000000000000000000000000`. Todos los desplazamientos son relativos al módulo. Se conservan los [cambios del cuarto arranque](../fourth-boot-2026-12-10.md) que evitan abrir el servicio USB incompatible y crean un evento real del SDK.

- El único salto directo al constructor de contexto en +0xcdebc0 está en +0xcdc344 y se omite en el perfil sin conexión. La escritura identificada en +0xcdecdc deja de ejecutarse. La entrada +0x36f4148 apunta a la variable de contexto +0x378ecb8. El identificador en +0x378ec98 es otra variable.
- En +0x259fb8 el juego prueba el primer formato aunque no haya sala de GameChat. La lectura en +0x25a69c obtiene el contexto nulo. En +0x25a6ac la carga de la tabla virtual usa x0 igual a cero. Coinciden LR +0x259fbc, FAR 0, x1 +0x2dc32a4 y x8 +0x378ec98. El fallo es anterior a la llamada virtual.
- Se verificaron doce llamadas directas al sondeo en +0x25a680, repartidas entre tres grupos de cuatro. Dos usan la misma lista de formatos. La función de apertura en +0x1c6b630 tiene cuatro llamadas y la misma dependencia. Las operaciones posteriores de captura y cierre dependen del estado de apertura y se mantienen.

## Candidato doce

Los dos cambios nuevos de MAIN proceden del análisis de esta versión. El antecedente de cámara de [mkw-recomp](https://github.com/adriadam10/mkw-recomp/blob/5675ef1598637ced4f81ca9067e44956a81991ea/recomp/patches-mkw-180.txt) cubría el contexto inicial. Las dos guardas se implementaron en [ensamblador propio](../../../games/mario-kart-world/versions/917504/asm/03-offline-camera.s).

| Sitio | Original | Reemplazo reubicable | Con contexto | Sin contexto |
| --- | --- | --- | --- | --- |
| +0x25a6ac | `0xf9400008` | `b:cave+0x40` | Carga original, vuelve a +0x25a6b0 | w0 = 0x7c4, vuelve a +0x25a6b8 |
| +0x1c6b660 | `0xf9400008` | `b:cave+0x54` | Carga original, vuelve a +0x1c6b664 | w0 = 0x7c4, vuelve a +0x1c6b670 |

Ambas funciones reconocen explícitamente el resultado no exitoso `0x7c4`. No se le asigna un nombre oficial. Se mantienen la validación de resultados de MAIN, las llamadas de servicio cuando hay contexto y las rutas fatales ante errores inesperados. Al agotar los formatos, MAIN marca la cámara como no disponible. El ayudante en +0x2995000 termina con el byte de salida en cero, sin marcar apertura ni escribir el identificador. El estado en +0x2994bb0 agota los reintentos y pasa a 0. La ruta de éxito conserva el estado 3.

### Protecciones de memoria

En la ejecución anterior una lectura de 0x45c700 bytes en el desplazamiento 0x2d0cf5690 devolvió 0xd401. La imagen empaquetada se lee en operaciones de hasta 4 MiB, que reutilizan el mensaje TLS. Durante esas operaciones la recuperación de memoria podía perder de vista la parte pendiente del destino del juego. Ahora se excluye el rango original de IStorage durante toda la llamada. Se conservan los errores reales y se distingue en el registro un rechazo del kernel al enviar IFile. El registro anterior no identifica por sí solo la causa de 0xd401 ni demuestra daños en la SD.

En el arranque once, los pools 2574, 2593 y 2596 de 36, 4 y 100 KiB fueron rechazados por la reserva normal de 128 MiB. La textura 30962 terminó blanca. El perfil permite intentar estos mapeos después de recuperar memoria. Solo admite el pool completo, sin alias, con flags 0x21, bloques de 64 KiB y tamaño de hasta 128 KiB. Exige que la última muestra deje 80 MiB tras el cargo y limita el gasto adicional acumulado a 512 KiB en todo el proceso. Cuenta todos los bloques tocados, incluidos los parciales, antes de mapear. Los intentos fallidos consumen presupuesto y propagan el error. Los tres casos medidos suman como máximo 320 KiB con esta regla. El límite se refiere al respaldo de estos pools. El resto del proceso puede seguir consumiendo RAM. La política de ventanas compartidas se mantiene.

## Verificación y actualización

- `make check-cave`, `make check-public`, `make -C app FRONT=game` y las pruebas de perfil, memoria, RomFS, NVN, devolución de páginas y VP9 comprueban la compilación y las rutas ejercitadas.
- `python3 -I tests/profile/verify_mkw_workers.py EXEFS --stress` verifica los 15 segmentos y las 23 instrucciones originales. Con el material local se reprodujeron el fallo observado y el segundo acceso potencial al restaurar las dos instrucciones originales. Se ejecutaron las rutas corregidas de MAIN con contexto ausente, servicio simulado con éxito, error reconocido y error fatal, ocho formatos, limpieza de estados anteriores y reintentos. Las pruebas de CPU no simulan el rendimiento de la consola.
- El NSP del candidato y su `game.ini` son una pareja de **23 parches y 205 palabras auxiliares**. Con el juego cerrado, conservar la pareja anterior fuera del árbol de juegos activo. Crear e instalar el título nuevo con el mismo ID y actualizar `switch/ounce2nx/games/mario-kart-world/game.ini`. Se mantienen los módulos, las seis partes ya verificadas, el paquete de shaders y los ajustes personales. No hace falta regenerar los vídeos.
- Falta evidencia física de que el título supere el sondeo, mantenga RAM suficiente, respalde las texturas y presente una imagen propia. Los envíos de comandos, por sí solos, no demuestran una imagen visible ni acceso al menú.

## Portable de Windows para el arranque doce

[Descargar el ZIP de Windows x86-64](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/50845001504/artifacts/17458057444) · [Descargar game.ini para la SD](https://raw.githubusercontent.com/kbdfh98uv/Ounce2NX-MKW/d0a5abf2a80d3b8365aaa31754d65e954bf9d606/games/mario-kart-world/boot-12/game.ini) · [Ver el archivo en GitHub](../../../games/mario-kart-world/boot-12/game.ini)

### Si ya tenés la SD del arranque once

1. Cerrá el juego y guardá afuera de la carpeta activa el instalador anterior y su `game.ini`. Conservá una copia de seguridad de las partidas.
2. Extraé los dos ZIP en una carpeta nueva. Abrí `Ounce2NX.exe`, elegí **Mario Kart World** y seleccioná la misma copia del juego. Configurá tus claves locales en **Setup** y generá el NSP con **Build the title**. El instalador anterior contiene el runtime que falló.
3. Copiá el [game.ini de esta versión](https://raw.githubusercontent.com/kbdfh98uv/Ounce2NX-MKW/d0a5abf2a80d3b8365aaa31754d65e954bf9d606/games/mario-kart-world/boot-12/game.ini) a `switch/ounce2nx/games/mario-kart-world/game.ini` en la SD. Si el navegador abre el texto, usá **Guardar como** y verificá que el nombre no termine en `.txt`. Instalá el NSP nuevo en la consola con el mismo ID de título. Copiar el archivo NSP a la tarjeta por sí solo no cambia el título instalado.
4. Mantené los seis archivos de la RomFS, sus metadatos, el ExeFS, los shaders y `settings.ini`. Si preferís que la aplicación verifique los archivos de la tarjeta, usá **Choose a pack** con el paquete anterior de 11.581 claves y su `shaders.uam.json` al lado. **Copy packed RomFS** o **Recheck and update** comprueba y reutiliza la imagen coincidente, y escribe el mismo perfil de SD. También en este caso queda por instalar el NSP.

El [perfil publicado](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/50868953147) pasó las pruebas de identidad. Se generó con `sdftp.ini_text` y se comparó la descarga de GitHub con la copia efectuada bajo Wine. El archivo enlazado conserva `handheld_clocks = system`, igual que la transferencia de la portable. La referencia en `checkout/build/mkw-runtime/game.ini` omite la selección del reloj. Ambas variantes pasaron el control del lanzador. Las dos combinaciones cruzadas de runtime y perfil entre once y doce fueron rechazadas.

| Elemento | Valor verificado |
| --- | --- |
| Código en main | [fa4f812](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/fa4f81286eeadc7aab2a216f70482daa6b415a9e) |
| Portable | [0ecab63](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/0ecab63806d686c9455eb4f70a47636858e97700) |
| Runtime de Actions | `9fddbf3161f29069` |
| Compilador UAM | `cb4b40da7dfd5490` |
| SHA-256 del ZIP de Actions | `d97a7bf827e0b5fc4c7b1862f0d381ef59ec2cff0e674293025bad945c986830` |
| SHA-256 de Ounce2NX-windows-x86_64.zip | `69cce6ce003c527280e6736c25987efdd1c1b1d455968d10684e4cc2552aaa17` |
| SHA-256 del NSO de la portable | `1a9e9b9649c595a2ae86ed527b0cd52b79428cc22ecbb440718dac058234270a` |
| SHA-256 de game.ini para la SD | `4d0ba30c0772d347ecb4d4dbb1a89a8cc962eb33854cf0734432a94418eb5307` |

### Alcance de las comprobaciones

- GitHub Actions completó [el runtime ARM64](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/50844840106), [el perfil](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/50844840158), [la compilación de pruebas de mesh](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/50844839988) y [la portable](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/50845001504). El NSO descargado de main coincide byte por byte con el empaquetado para Windows. Su sección de instrucciones coincide con la compilación local. La identificación de compilación local es distinta.
- Pasaron 140 pruebas de perfil en main. En la rama de Windows pasaron 148 pruebas de perfil y 32 de compatibilidad. La ejecución de MAIN con el perfil descargado probó la cámara y acumuló 30.240 tareas sintéticas en las series de estrés de trabajadores. Las llamadas al sistema y el servicio de cámara se simularon. Las pruebas no reproducen la planificación temporal de Horizon.
- El [ensayo ARM64 de memoria y RomFS](../../../tests/cpu/verify_mkw_pressure.py) pasó en [la ejecución que lo incorporó](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/50868687176) y en [la del perfil publicado](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/50868946985). El NSO de ambas coincide con el de la portable. El ensayo ejercita el código enlazado con datos sintéticos. Los tres rangos de GPU tocan cuatro bloques diferentes de 64 KiB y se cobran cinco por precaución. Se comprobaron el límite, la propagación de fallos y la exclusión del destino completo durante la recuperación de memoria. La lectura de 0x45c700 se completó en dos operaciones y, simulando lecturas parciales, en 22. Pasaron los cinco cruces de parte y el rechazo de tamaños inválidos. Un error de kernel 0xd401 y uno de servicio 0x12402 se devolvieron intactos.
- El listado de 206.202 archivos reconstruyó el tamaño y distribución esperados. El desplazamiento del fallo de lectura anterior coincide con el comienzo de una textura de cielo dentro de la parte 2. El CSV permite localizar el archivo, sin validar su contenido. El examen del ExeFS y de los 11.581 shaders se hizo con los archivos privados y un directorio de prueba que reproducía el nombre del marcador de versión del listado. El índice reconstruido contiene 3.550 entradas de vértices, 7.303 de fragmentos y 728 de cómputo.
- Bajo Wine de 64 bits, los intérpretes y motores incluidos en ambas portables actualizaron una misma tarjeta simulada. Se usó el ExeFS privado, el paquete reconstruido y una RomFS sintética de 5.556 bytes en seis partes. Las tres modalidades de copia conservaron los hashes y tiempos de modificación de las partes. La transferencia del instalador se comprobó con un archivo de prueba y su recibo. No se generó ni instaló un NSP real y no se accedió a la SD física.
