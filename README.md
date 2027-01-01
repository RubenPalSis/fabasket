# Fabasket — propuesta independiente
Rediseño responsive de navegación federativa, sin afiliación ni pretensión de ser la web oficial. Los documentos iniciales son enlaces a fuentes oficiales revisadas el 1 de enero de 2027; no se copian PDFs, artículos, marcas ni imágenes de terceros. Los apartados secundarios enlazan al portal oficial.
 
## Publicación y gestión
Sitio estático sin dependencias, publicado desde main en GitHub Pages. Se puede probar localmente con `python3 -m http.server 8000`. La sección #admin permite crear, eliminar y sustituir PDF, editar noticias y publicar cambios en una sola confirmación de Git. Los borradores viven en memoria hasta publicarlos; no se guardan automáticamente. Se requiere introducir un token fine-grained de GitHub con acceso únicamente a este repositorio y Contents: Read/Write. No se almacena el token en el código ni localStorage. La API de GitHub valida realmente la autorización. Sin token no puede publicar cambios. Hay comparación de HEAD y actualización no forzada para evitar sobrescribir cambios concurrentes. Los PDF subidos al repo son públicos y su historial Git permanece recuperable. No cargar documentos privados o personales.
 
La página de horarios y calendarios no se sincroniza automáticamente con FAB; el administrador actualiza el catálogo o el público consulta la fuente oficial enlazada. La web no modifica fabasket.com.
