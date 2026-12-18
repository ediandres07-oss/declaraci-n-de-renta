<?php
/* Páginas sencillas (políticas, términos, etc.) con el estilo de WorldPeak. */
get_header();
?>
<style>
body:not(.home) .nav{background:rgba(250,249,246,.92);backdrop-filter:saturate(1.6) blur(16px);-webkit-backdrop-filter:saturate(1.6) blur(16px);box-shadow:0 1px 0 rgba(18,19,22,.08);color:var(--tinta)}
.wpk-texto{font-size:17px;line-height:1.65;color:#3B3E45}
.wpk-texto h2{font-size:clamp(20px,2.4vw,24px);line-height:1.25;color:var(--tinta);margin:34px 0 10px}
.wpk-texto p{margin:0 0 14px}
.wpk-texto ul{margin:0 0 14px;padding-left:22px}
.wpk-texto li{margin:6px 0}
.wpk-texto h3{font-size:18px;line-height:1.3;color:var(--tinta);margin:22px 0 8px}
.wpk-texto a{color:var(--azul,#1E3A6E);text-decoration:underline}
</style>
<main>
<section class="seccion" style="padding-top:130px">
	<div class="env" style="max-width:860px">
	<?php while ( have_posts() ) : the_post(); ?>
		<h1 style="font-size:clamp(32px,5vw,52px);margin-bottom:24px"><?php the_title(); ?></h1>
		<div class="wpk-texto"><?php the_content(); ?></div>
	<?php endwhile; ?>
	</div>
</section>
</main>
<?php
get_footer();
