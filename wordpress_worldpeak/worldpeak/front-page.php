<?php
/* Página de inicio: el contenido son los bloques de la página «Inicio» (Páginas › Inicio). */
get_header();
echo '<main>';
while ( have_posts() ) {
	the_post();
	the_content();
}
echo '</main>';
get_footer();
