# Fuente JIS1 y acceso a los descriptores

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

En el inventario privado de Mario Kart World 1.8.0 se encontró una sola instrucción
`TEX` Ampere con código de operación `0xb60` que toma su identificador combinado
directamente de un banco de uniformes del juego entre `c[3]` y `c[16]`.
Corresponde al fragmento de la fuente JIS1. Lee la palabra 4 de `c[3]`, en el
desplazamiento de **16 bytes** del primer búfer de uniformes del juego.

El traductor anterior declaraba un sampler estático. El empaquetador podía
resolver las tablas del controlador en `c[2]` y contaba ese sampler de `c[3]`
como omitido. Traducir de nuevo el shader es necesario para corregir los
paquetes antiguos.

## Implementación

`InstEmitAmpereMem.ATex` convierte la referencia directa al uniforme en un
operando de la GPU cuando el destino acepta los pools de descriptores y
samplers separados. `BindlessElimination` conserva esa lectura y deriva por
`GenerateBindlessAccess` los índices de textura y sampler. El GLSL generado usa
`GL_ARB_bindless_texture`. Se mantienen la coordenada, el canal leído y el
cálculo de color. La ruta estática para `c[2]` sigue siendo la misma.

En `src/runtime/nvn.c`, `nvnDeviceGetTextureHandle` combina los 20 bits bajos
del índice de textura y los 12 altos del índice de sampler. El registro de
descriptores escribe en esos mismos índices. En `src/runtime/nvn_dk.c`,
`OP_TEX_POOL` y `OP_SAMP_POOL` enlazan las tablas de deko3d y el banco
`c[3]` se enlaza al slot 0 del fragmento. Los tamaños reflejados de 2²⁰ y
2¹² describen la capacidad de los campos. Las tablas reales siguen teniendo
el tamaño indicado por el juego. El acceso se hace en la GPU con el uniforme
vigente al dibujar, sin leer direcciones de invitado en CPU ni reservar
tablas adicionales.

## Comprobaciones

- `dotnet o2n_xlate.dll selftest` traduce muestras sintéticas cuya única
  lectura del uniforme es el identificador. Cubre los bancos 3 y 16, dos
  componentes de vector, las máscaras y los desplazamientos. Comprueba
  también el banco 2 y cada capacidad del destino desactivada por separado.
- `python3 tests/shaders/test_uam_menu.py`, con el compilador del proyecto
  instalado, comprueba que una lectura sintética del mismo tipo genera
  exactamente un `TEX.B` Maxwell y ningún `TEX` estático.
- En la compilación aislada del fragmento privado se verificaron la lectura
  del primer componente del segundo vector del banco 3, el enlace del
  uniforme en la posición 1, un `TEX.B` en el DKSH y cero enlaces omitidos
  en el paquete. Antes se omitía uno.

La verificación fuera de la consola cubre traducción, compilación y empaquetado.
Falta observar los descriptores y el contenido del uniforme durante un dibujo
real para confirmar la apariencia de los glifos.
