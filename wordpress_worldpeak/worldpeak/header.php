<!doctype html>
<html <?php language_attributes(); ?>>
<head>
<meta charset="<?php bloginfo( 'charset' ); ?>">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0B0C0E">
<?php if ( ! has_site_icon() ) : $wpk_a = get_template_directory_uri() . '/assets/'; ?>
<link rel="icon" type="image/png" sizes="32x32" href="<?php echo esc_url( $wpk_a . 'icono-32.png?v=' . WPK_VER ); ?>">
<link rel="apple-touch-icon" href="<?php echo esc_url( $wpk_a . 'icono-180.png?v=' . WPK_VER ); ?>">
<?php endif; ?>
<?php if ( is_front_page() ) : ?>
<meta name="description" content="Agencia de viajes en Medellín (RNT 305597): vuelos, hoteles, paquetes y experiencias nacionales e internacionales, con asesoría de principio a fin.">
<?php endif; ?>
<script>document.documentElement.classList.add('js')</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,700;12..96,800&family=DM+Sans:opsz,wght@9..40,400;9..40,500;9..40,700&display=swap" rel="stylesheet">
<?php wp_head(); ?>
</head>
<body <?php body_class(); ?>>
<?php wp_body_open(); ?>
<?php include get_template_directory() . '/inc/encabezado.php'; ?>
