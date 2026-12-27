# MKW 1.8.0 en Switch V1, décimo arranque físico

> [!NOTE]
> **Registro histórico — proyecto discontinuado (2026-12-27).** Este documento conserva la evidencia y las limitaciones de su momento; las tareas pendientes no son planes activos. Véase el [estado final del proyecto](../final-status.md).

## Qué pasó

El runtime `88feb08ccf1597ba` abrió la actualización 917504. El proceso se quedó sin memoria durante la inicialización. El primer fotograma del juego y el menú siguen sin confirmación. Los resultados corresponden al arranque diez. Los cambios para el once se comprobaron fuera de la consola.

| Observación en los registros | Alcance de la evidencia |
| --- | --- |
| RomFS empaquetada de 23.500.548.960 bytes en seis partes | La consola montó la imagen. No se comprobó cada lectura del juego. |
| Índice de 11.581 shaders | El contador llegó a cuatro cargas, con cero ausentes y cero excesos de memoria temporal en esa muestra. Se guardó una sola clave en el archivo de seguimiento. El 0 de la segunda columna identifica la parte del paquete. |
| 94 creaciones, 93 inicios, ningún error al crear o iniciar | Máximo observado de 91/96 en 18 muestras y 90/96 al detenerse. El muestreo puede perder picos. No reapareció el acceso nulo del arranque nueve. |
| Cola 1, envío 64, 3.259 registros, 63 dibujos, cero omisiones contabilizadas | También hubo 369 errores acumulados de deko3d. La única presentación demostrada es el fondo negro inicial del runtime. No hay presentación NVN confirmada. |
| Proceso de 3.284/3.285 MiB y 0 MiB libres al final | Los contadores redondean por separado. Los 2.754 MiB de bloques de la reserva diferida son una cota superior incluida en el proceso. Se recuperaron 87 MiB en 14 pasadas. |

## Fallo y límites del diagnóstico

La primera excepción registrada fue una escritura de ocho bytes en el bucle de copia de coincidencias de un bloque comprimido, dentro de la función que empieza en MAIN+0xe4e20. El hilo 682 ejecutó `str x27, [x18], #8` en MAIN+0xe50b8, con x18 igual a FAR, `0x3edcb30000`. ESR `0x92000047` indica una traducción de página fallida al escribir. Los hilos 683 y 684 se detuvieron en la misma instrucción. El destino cae justo en un límite de 64 KiB. La rutina reutiliza LR como dato.

El registro también muestra siete fallos de mapeo en la reserva diferida, uno antes de la llamada al sistema 0x21, y 4.078 esperas de 5 ms acumuladas entre hilos. El primer bloque que falló allí fue `0x4ddffd0000`, con resultado `0x10801`. En el arranque ocho ese código correspondió a la creación de un hilo. En este caso falló una petición de memoria. El primer FAR pertenece a otra zona. No se pudo establecer si precisamente esa página había sido devuelta por el recuperador. El orden de las líneas entre hilos tampoco establece causalidad.

Las consultas que devolvieron cero en MAIN+0xa6f854 preceden a una comprobación del valor y a la inicialización del pool cuando falta. No justifican sustituir el puntero. El texto ARM64 descomprimido del portable anterior coincide con el enlazado localmente. Cuatro trazas de error 0x367 pasan por la creación de un bloque en `share_range`. En el caso del pool 63 se creó después un bloque individual de 16 KiB. Las trazas disponibles no identifican los 369 errores. Hubo además 51 avisos de falta de margen para mapear recursos gráficos.

## Cambios experimentales para el arranque once

### Imágenes de salida

Se mantiene el identificador completo de MAIN `d00e4f399e411d0613aa8d26b1c02fef00000000000000000000000000000000`. Los desplazamientos son relativos al texto de MAIN. La referencia de ubicación fue el conjunto `output` de [mkw-recomp, Adrià, MIT](https://github.com/adriadam10/mkw-recomp/blob/5675ef1598637ced4f81ca9067e44956a81991ea/recomp/patches-mkw-180.txt). Se verificaron el constructor GraphicsSystem, la copia de la configuración y las instrucciones originales en el ExeFS 1.8.0. El perfil usa dos inmediatos propios sin incorporar el cargador de esa referencia.

| Desplazamiento | Original | Nuevo | Campo |
| --- | --- | --- | --- |
| 0xdce850 | 0xd281e00a | 0xd280a00a | ancho de 3840 a 1280 |
| 0xdce854 | 0xf2c10e0a | 0xf2c05a0a | alto de 2160 a 720 |

En 0xdce858 se conserva la escritura de x10 en la pila a +0x24. La ventana de la consola era de 1280×720 con tres imágenes. El motor creó tres texturas de 3840×2160 de unos 95 MiB en el pool 2. A cuatro bytes por píxel, la diferencia bruta teórica para tres imágenes es de 84,375 MiB. Hay que medir la asignación real, su alineación y los resultados del escalado. La escena interna de 2560×1440, la proporción 16:9 y el número de imágenes se conservan.

### Memoria gráfica

El pool físico 14 de 285 MiB tenía 284 MiB sin materializar antes de las vistas 15 a 18. Las cuatro vistas cubren el mismo intervalo físico. Se cuentan los bytes una sola vez. El muestreo posterior de páginas en cero no permite descartar sus datos.

* En una vista dispersa completa sin dirección expuesta se permite diferir el respaldo físico con caché de CPU únicamente para las combinaciones 0x18c y 0x2a1, dentro del heap gestionado. Los accesos de CPU conservan la ruta de fallos original. Al usar una textura o un búfer se asigna el intervalo necesario redondeado a ventanas de 2 MiB y se limpia la caché antes de exponerlo a la GPU. Pedir la dirección de todo el pool puede consumir el ahorro completo. Los mapeos propios del juego quedan fuera de esta ampliación.
* Las divisiones reservan metadatos antes de retirar una entrada. Si falla la asignación se propaga el error. El contenido pendiente queda disponible para reintentar. Se conservan las clases de imagen y los identificadores compartidos cuando los intervalos físicos coinciden.
* Las ventanas compartidas nuevas de 256 KiB requieren una única región de heap residente, de lectura y escritura, sin atributos especiales. Si la consulta falla o el intervalo no cumple las condiciones, sigue la ruta individual. Se mantienen el margen de 128 MiB y las tareas de los trabajadores.
* El manejador de excepciones registra por separado el bloque de 64 KiB que no se pudo restaurar, el resultado del sistema y las esperas. Se guardan inmediatamente las primeras ocho claves distintas de shaders para evitar que se pierdan al abortar antes de una presentación.

### Verificación previa

Se ejecutaron localmente la auditoría de los 15 segmentos privados y de las 21 palabras originales, el cargador C y las instrucciones ARM64 originales y modificadas con centinelas alrededor de los campos escritos. La prueba de estrés de trabajadores ejecutó 30.240 tareas con planificación simulada. Las 137 pruebas del perfil y cuatro casos de memoria pasaron. Los ensayos del ELF AArch64 cubrieron 768 máscaras de programas, lectura de paquetes, VP9, mapeos y seis rutas de recuperación de bloques con respuestas simuladas del sistema. Los casos de prueba del pool incluyen los cuatro alias, fallos de reserva y mapeo, reintento, extremo final de 1 MiB y liberación de referencias.

La validación física debe distinguir tamaño real del pool 2, materialización de las vistas, errores del controlador, memoria disponible y primera presentación de contenido del juego. La compilación y estas pruebas no demuestran equivalencia de los 30 NDSR en Maxwell, soporte completo de mesh/task ni estabilidad en consola.

### Actualización y vuelta atrás

Mantener juntos el instalador, la configuración y el `game.ini` de cada versión. El perfil nuevo exige 21 parches y 195 palabras auxiliares. Usar el mismo identificador de título y conservar las partidas. La imagen de seis partes y el paquete de shaders del arranque diez conservan sus formatos. La herramienta de Windows permite verificar y reutilizar una imagen activa coincidente. Guardar las copias de seguridad fuera del directorio de juegos de Ounce2NX. Para volver al arranque diez, restaurar juntos el título anterior y su perfil de 19 parches.

## Artefacto verificado para el arranque once

[Descargar el portable de Windows x86-64](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/50733050628/artifacts/17410335732) · [Ejecución de Windows y Switch](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/50733050628) · [Instrucciones del portable](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/1bb8785f5101d11fad60f486962516275533462a/docs/mkw/windows-native-integration.md)

| Elemento | Valor verificado |
| --- | --- |
| Commit de Windows | `1bb8785f5101d11fad60f486962516275533462a` |
| Runtime esperado | `7fb47c1b950c3aad` |
| Compilador de shaders | `cb4b40da7dfd5490` |
| SHA-256 del ZIP interno `Ounce2NX-windows-x86_64.zip` | `f456bfd68a868c7f4ba0c5a3c25b690bfa87ad0ec3c66f7f377941ffc40ed940` |
| SHA-256 de `o2n-game.nso` en ese portable | `0f8b8bb20f3d5c78a727104486204132268a4df35d20d4c9b5a1e25294c8885e` |

Pasaron [la compilación AArch64 y las pruebas del ELF](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/50732899281), [la identidad de versión](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/50732959270) y los tres trabajos del portable. Se descargaron los archivos publicados y se verificaron sus sumas. Los 1.210.912 bytes de texto ARM64 descomprimido del portable coincidieron con los de la compilación local probada. La rama de Windows pasó localmente 32 pruebas específicas de Windows y 145 de perfil. El trabajo de GitHub en Windows ejecutó la comprobación del paquete sin interfaz gráfica.

### Comprobaciones locales complementarias

* **Copia del hilo 682.** Se ejecutó en Unicorn el bucle del MAIN privado a partir de +0xe5084 con datos sintéticos, distancia de copia de 80 bytes y los límites registrados. Dejando sin mapear el siguiente bloque de 64 KiB se reprodujeron PC, FAR y la escritura de ocho bytes. Tanto con el bloque presente desde el principio como al incorporarlo en el fallo, se copiaron los 1.544 bytes esperados y quedó intacta la zona siguiente. Queda abierta la causa de la ausencia de esa página en hardware.
* **Memoria.** En una prueba adicional con ASan y UBSan se compararon 30.000 operaciones de mapeo, corte y reintento con un modelo por página. Con llamadas gráficas simuladas se liberaron los 30.984 identificadores creados y no se perdieron intervalos.
* **Seis partes.** Se reprodujeron las rutas y tamaños del listado de 206.202 archivos con contenido sintético. Se comprobaron 412.404 extremos mediante el lector C y cinco cruces de parte. La segunda publicación conservó las seis partes sin volver a escribirlas. Alterar el último byte de la parte 5 produjo un rechazo y conservó la imagen activa.
* **Actualización de Windows.** Se ejecutaron con Wine de 64 bits los motores y los intérpretes incluidos en ambos portables. Se utilizó el ExeFS privado, el paquete reconstruido de 11.581 shaders, una RomFS mínima y datos de transferencia ficticios para el instalador. La copia conservó la imagen existente y el paquete, actualizó el perfil y señaló la reinstalación pendiente. El lanzador C de prueba aceptó en la SD simulada los cinco módulos, 21 parches y 195 palabras. La comprobación del paquete nuevo rechazó la combinación con el runtime anterior. No se instaló el título ni se probó la GPU de la consola.

Para actualizar desde el arranque diez, extraer ambos ZIP en una carpeta nueva. Abrir **Mario Kart World** y seleccionar el volcado local del juego. Elegir el paquete anterior con **Choose a pack**, manteniendo junto a él `shaders.uam.json`. Usar **Build the title** y **Comprobar-MKW.cmd**. Con el juego cerrado y la SD montada, usar **Copy packed RomFS**. Si la imagen coincide se verifica y reutiliza. La copia del nuevo NSP a la tarjeta deja pendiente su instalación. Evitar mezclar el instalador del arranque diez con el perfil de 21 parches.
