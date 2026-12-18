<?php
/**
 * Tema WorldPeak Travel Agency.
 *
 * - Inicio: página «Inicio» hecha con bloques (Páginas › Inicio).
 * - Planes: menú «Planes» del escritorio; cada plan tiene foto, resumen, precio «desde»,
 *   fechas de salida y el detalle (tablas, itinerario, incluye) en el editor.
 *   Las salidas cuya fecha ya pasó no se muestran.
 * - Asesor 24/7: el navegador le habla a /wp-json/worldpeak/v1/chat y este sitio
 *   le pasa la pregunta al asesor de WorldPeak en tributando.co.
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

define( 'WPK_VER', '1.0.9' );
define( 'WPK_WA', '573234972854' );
define( 'WPK_ASESOR', 'https://tributando.co/api/chat' );

/* ---------------------------------------------------------------- Básico */

add_action( 'after_setup_theme', function () {
	add_theme_support( 'title-tag' );
	add_theme_support( 'post-thumbnails' );
	add_theme_support( 'html5', array( 'search-form', 'gallery', 'caption', 'style', 'script' ) );
	add_theme_support( 'responsive-embeds' );
} );

add_action( 'wp_enqueue_scripts', function () {
	$base = get_template_directory_uri() . '/assets/';
	wp_enqueue_style( 'worldpeak', $base . 'worldpeak.css', array(), WPK_VER );
	wp_enqueue_script( 'worldpeak', $base . 'worldpeak.js', array(), WPK_VER, true );
	wp_add_inline_script( 'worldpeak', 'var WPK=' . wp_json_encode( array( 'chat' => rest_url( 'worldpeak/v1/chat' ) ) ) . ';', 'before' );
	if ( is_front_page() ) {
		wp_enqueue_script( 'instagram-embed', 'https://www.instagram.com/embed.js', array(), null, true );
	}
} );

/* ------------------------------------------------------------------ Planes */

function wpk_campos() {
	return array(
		'wpk_tipo'          => 'Tipo',
		'wpk_regional'      => 'Regional (Antioquia)',
		'wpk_resumen'       => 'Resumen (una línea)',
		'wpk_incluye_corto' => 'Qué incluye, en corto',
		'wpk_foto'          => 'Foto (enlace; si pone «Imagen destacada», se usa esa)',
		'wpk_desde'         => 'Precio «desde»',
		'wpk_desde_sub'     => 'Texto bajo el precio',
		'wpk_fechas'        => 'Fechas de salida',
	);
}

add_action( 'init', function () {
	register_post_type( 'wpk_plan', array(
		'labels'        => array(
			'name'          => 'Planes',
			'singular_name' => 'Plan',
			'menu_name'     => 'Planes',
			'all_items'     => 'Todos los planes',
			'add_new'       => 'Agregar plan',
			'add_new_item'  => 'Agregar plan',
			'edit_item'     => 'Editar plan',
			'search_items'  => 'Buscar planes',
			'not_found'     => 'No hay planes',
		),
		'public'        => false,
		'show_ui'       => true,
		'show_in_menu'  => true,
		'show_in_rest'  => true,
		'menu_position' => 5,
		'menu_icon'     => 'dashicons-palmtree',
		'supports'      => array( 'title', 'editor', 'thumbnail', 'page-attributes', 'custom-fields' ),
	) );
	foreach ( array_keys( wpk_campos() ) as $clave ) {
		register_post_meta( 'wpk_plan', $clave, array(
			'type'          => 'string',
			'single'        => true,
			'show_in_rest'  => true,
			'auth_callback' => function () {
				return current_user_can( 'edit_posts' );
			},
		) );
	}
} );

add_action( 'add_meta_boxes', function () {
	add_meta_box( 'wpk_datos', 'Datos del plan (tarjeta de la página)', 'wpk_caja_datos', 'wpk_plan', 'normal', 'high' );
} );

function wpk_caja_datos( $post ) {
	wp_nonce_field( 'wpk_guardar', 'wpk_nonce' );
	$v = function ( $k ) use ( $post ) {
		return get_post_meta( $post->ID, $k, true );
	};
	$tipo = $v( 'wpk_tipo' ) ? $v( 'wpk_tipo' ) : 'nac';
	?>
	<style>.wpk-c label{display:block;font-weight:600;margin:14px 0 4px}.wpk-c input[type=text],.wpk-c textarea{width:100%}.wpk-c small{color:#646970}</style>
	<div class="wpk-c">
		<label>Tipo</label>
		<select name="wpk_tipo">
			<option value="nac" <?php selected( $tipo, 'nac' ); ?>>Nacional</option>
			<option value="int" <?php selected( $tipo, 'int' ); ?>>Internacional</option>
		</select>
		<label><input type="checkbox" name="wpk_regional" value="1" <?php checked( $v( 'wpk_regional' ), '1' ); ?>> Plan regional (Antioquia)</label>
		<label>Resumen (una línea)</label>
		<input type="text" name="wpk_resumen" value="<?php echo esc_attr( $v( 'wpk_resumen' ) ); ?>" placeholder="Ej.: 4 días y 3 noches en San Andrés">
		<label>Qué incluye, en corto</label>
		<input type="text" name="wpk_incluye_corto" value="<?php echo esc_attr( $v( 'wpk_incluye_corto' ) ); ?>" placeholder="Ej.: Tiquetes, hotel todo incluido y traslados">
		<label>Foto (enlace)</label>
		<input type="text" name="wpk_foto" value="<?php echo esc_attr( $v( 'wpk_foto' ) ); ?>">
		<small>Si le pone «Imagen destacada» al plan (panel de la derecha), se usa esa foto.</small>
		<label>Precio «desde»</label>
		<input type="text" name="wpk_desde" value="<?php echo esc_attr( $v( 'wpk_desde' ) ); ?>" placeholder="Ej.: $1.250.000 (vacío = «Precio al cotizar»)">
		<label>Texto bajo el precio</label>
		<input type="text" name="wpk_desde_sub" value="<?php echo esc_attr( $v( 'wpk_desde_sub' ) ); ?>" placeholder="Ej.: por persona">
		<label>Fechas de salida</label>
		<textarea name="wpk_fechas" rows="5" placeholder="2027-03-24 | 24 al 28 de marzo"><?php echo esc_textarea( $v( 'wpk_fechas' ) ); ?></textarea>
		<small>Una por línea: la fecha en que sale (AAAA-MM-DD), una raya vertical «|» y cómo se ve en la tarjeta. Cuando la fecha pasa, deja de mostrarse sola.</small>
	</div>
	<?php
}

add_action( 'save_post_wpk_plan', function ( $post_id ) {
	if ( ! isset( $_POST['wpk_nonce'] ) || ! wp_verify_nonce( sanitize_key( $_POST['wpk_nonce'] ), 'wpk_guardar' ) ) {
		return;
	}
	if ( ( defined( 'DOING_AUTOSAVE' ) && DOING_AUTOSAVE ) || ! current_user_can( 'edit_post', $post_id ) ) {
		return;
	}
	$tipo = isset( $_POST['wpk_tipo'] ) && 'int' === $_POST['wpk_tipo'] ? 'int' : 'nac';
	update_post_meta( $post_id, 'wpk_tipo', $tipo );
	update_post_meta( $post_id, 'wpk_regional', empty( $_POST['wpk_regional'] ) ? '' : '1' );
	foreach ( array( 'wpk_resumen', 'wpk_incluye_corto', 'wpk_desde', 'wpk_desde_sub' ) as $k ) {
		update_post_meta( $post_id, $k, sanitize_text_field( wp_unslash( isset( $_POST[ $k ] ) ? $_POST[ $k ] : '' ) ) );
	}
	update_post_meta( $post_id, 'wpk_foto', esc_url_raw( wp_unslash( isset( $_POST['wpk_foto'] ) ? $_POST['wpk_foto'] : '' ) ) );
	update_post_meta( $post_id, 'wpk_fechas', sanitize_textarea_field( wp_unslash( isset( $_POST['wpk_fechas'] ) ? $_POST['wpk_fechas'] : '' ) ) );
} );

/** Hoy en Colombia (AAAA-MM-DD). */
function wpk_hoy() {
	$z = new DateTimeZone( 'America/Bogota' );
	return ( new DateTime( 'now', $z ) )->format( 'Y-m-d' );
}

/** Fechas vigentes del plan: [lista de textos, hay_lineas]. */
function wpk_proximas( $id ) {
	$hoy    = wpk_hoy();
	$lineas = array_filter( array_map( 'trim', explode( "\n", (string) get_post_meta( $id, 'wpk_fechas', true ) ) ) );
	$vivas  = array();
	foreach ( $lineas as $l ) {
		$partes = array_map( 'trim', explode( '|', $l, 2 ) );
		$fecha  = preg_match( '/^\d{4}-\d{2}-\d{2}$/', $partes[0] ) ? $partes[0] : '';
		$texto  = isset( $partes[1] ) ? $partes[1] : ( $fecha ? '' : $partes[0] );
		if ( '' === $texto ) {
			$texto = $fecha;
		}
		if ( '' === $fecha || $fecha >= $hoy ) {
			$vivas[] = $texto;
		}
	}
	return array( $vivas, count( $lineas ) > 0 );
}

function wpk_foto( $id ) {
	if ( has_post_thumbnail( $id ) ) {
		return get_the_post_thumbnail_url( $id, 'large' );
	}
	return (string) get_post_meta( $id, 'wpk_foto', true );
}

function wpk_wa( $texto ) {
	return 'https://wa.me/' . WPK_WA . '?text=' . rawurlencode( $texto );
}

add_shortcode( 'worldpeak_planes', function () {
	$planes = get_posts( array(
		'post_type'      => 'wpk_plan',
		'post_status'    => 'publish',
		'posts_per_page' => -1,
		'orderby'        => array( 'menu_order' => 'ASC', 'date' => 'ASC' ),
	) );
	$n_nac = 0;
	$n_int = 0;
	foreach ( $planes as $p ) {
		if ( 'int' === get_post_meta( $p->ID, 'wpk_tipo', true ) ) {
			$n_int++;
		} else {
			$n_nac++;
		}
	}
	ob_start();
	?>
<section id="destinos" class="seccion" style="padding-top:0">
  <div class="env">
    <div class="cabeza">
      <div class="rv"><p class="ceja">Planes</p><h2>Nacionales e internacionales</h2></div>
      <div class="der rv" style="--d:.1s">
        <p class="lead">Todas nuestras salidas con fechas, precios e itinerario. Toque «Ver plan» y, si le gusta, cotícelo en un clic.</p>
      </div>
    </div>
    <div class="wp-tabs rv" role="tablist" aria-label="Tipo de plan">
      <button type="button" role="tab" class="on" aria-selected="true" data-wtab="nac">Nacionales <span><?php echo (int) $n_nac; ?></span></button>
      <button type="button" role="tab" aria-selected="false" data-wtab="int">Internacionales <span><?php echo (int) $n_int; ?></span></button>
    </div>
    <div class="wp-planes">
	<?php
	foreach ( $planes as $p ) :
		$tipo  = 'int' === get_post_meta( $p->ID, 'wpk_tipo', true ) ? 'int' : 'nac';
		$reg   = '1' === get_post_meta( $p->ID, 'wpk_regional', true );
		$foto  = wpk_foto( $p->ID );
		$res   = get_post_meta( $p->ID, 'wpk_resumen', true );
		$inc   = get_post_meta( $p->ID, 'wpk_incluye_corto', true );
		$desde = get_post_meta( $p->ID, 'wpk_desde', true );
		$sub   = get_post_meta( $p->ID, 'wpk_desde_sub', true );
		list( $vivas, $hay ) = wpk_proximas( $p->ID );
		$nombre = get_the_title( $p );
		?>
      <article class="wp-plan" data-tipo="<?php echo esc_attr( $tipo ); ?>"<?php echo 'nac' !== $tipo ? ' hidden' : ''; ?>>
        <button type="button" class="wp-foto" data-plan="<?php echo (int) $p->ID; ?>" aria-label="Ver plan <?php echo esc_attr( $nombre ); ?>"><?php if ( $foto ) : ?><img src="<?php echo esc_url( $foto ); ?>" alt="<?php echo esc_attr( $nombre ); ?>" loading="lazy"><?php endif; ?><span class="wp-tag"><?php echo esc_html( $reg ? 'Antioquia' : ( 'nac' === $tipo ? 'Colombia' : 'Internacional' ) ); ?></span></button>
        <div class="wp-cuerpo">
          <h3><?php echo esc_html( $nombre ); ?></h3>
          <?php if ( $res ) : ?><p class="wp-res"><?php echo esc_html( $res ); ?></p><?php endif; ?>
          <?php if ( $hay && ! $vivas ) : ?><p class="wp-fechas"><b>Nuevas fechas:</b> consúltenos</p>
          <?php elseif ( $vivas ) : ?><p class="wp-fechas"><b>Próximas salidas:</b> <?php echo esc_html( implode( ' · ', array_slice( $vivas, 0, 3 ) ) ); ?><?php echo count( $vivas ) > 3 ? esc_html( ' y ' . ( count( $vivas ) - 3 ) . ' más' ) : ''; ?></p><?php endif; ?>
          <?php if ( $inc ) : ?><p class="wp-inc"><?php echo esc_html( $inc ); ?></p><?php endif; ?>
          <div class="wp-pie">
            <div class="wp-precio"><?php if ( $desde ) : ?><small>desde</small><b><?php echo esc_html( $desde ); ?></b><small><?php echo esc_html( $sub ); ?></small><?php else : ?><b>Precio al cotizar</b><?php endif; ?></div>
            <button type="button" class="btn btn-prim wp-ver" data-plan="<?php echo (int) $p->ID; ?>">Ver plan</button>
          </div>
        </div>
      </article>
	<?php endforeach; ?>
      <article class="wp-plan wp-medida" data-tipo="todos">
        <div class="wp-cuerpo">
          <h3>Su viaje a la medida</h3>
          <p class="wp-inc">¿Tiene otro destino en mente? Tenemos más de 200 planes internacionales y más de 50 destinos en Colombia. Cuéntenos fechas y viajeros y se lo armamos.</p>
          <div class="wp-pie"><a class="btn btn-prim" href="#formulario" data-cotiza="Otro destino">Cotizar mi viaje</a></div>
        </div>
      </article>
    </div>
    <p class="wp-aviso">Precios por persona publicados por WorldPeak, sujetos a disponibilidad y a cambios sin previo aviso. Confírmelos al cotizar. Fotos de referencia.</p>
  </div>
</section>

<div class="wp-fondo" id="wpFondo" hidden>
  <div class="wp-modal" role="dialog" aria-modal="true" aria-labelledby="wpTitulo" tabindex="-1">
    <button type="button" class="wp-x" aria-label="Cerrar">×</button>
    <div id="wpCont"></div>
  </div>
</div>
	<?php
	foreach ( $planes as $p ) :
		$tipo    = 'int' === get_post_meta( $p->ID, 'wpk_tipo', true ) ? 'int' : 'nac';
		$foto    = wpk_foto( $p->ID );
		$nombre  = get_the_title( $p );
		$res     = get_post_meta( $p->ID, 'wpk_resumen', true );
		$inc     = get_post_meta( $p->ID, 'wpk_incluye_corto', true );
		$cuerpo  = $p->post_content;
		$cuerpo  = has_blocks( $cuerpo ) ? do_blocks( $cuerpo ) : wpautop( $cuerpo );
		?>
<template id="wp-det-<?php echo (int) $p->ID; ?>">
  <div class="wp-cab"><?php if ( $foto ) : ?><img src="<?php echo esc_url( $foto ); ?>" alt="" loading="lazy"><?php endif; ?><div><p class="ceja"><?php echo 'nac' === $tipo ? 'Plan nacional' : 'Plan internacional'; ?></p><h3 id="wpTitulo"><?php echo esc_html( $nombre ); ?></h3><?php if ( $res ) : ?><p><?php echo esc_html( $res ); ?></p><?php endif; ?></div></div>
  <?php if ( $inc ) : ?><p class="wp-incl"><?php echo esc_html( $inc ); ?></p><?php endif; ?>
  <?php echo do_shortcode( $cuerpo ); // phpcs:ignore -- contenido del editor ?>
  <div class="wp-acc">
    <a class="btn btn-prim" href="#formulario" data-cotiza="<?php echo esc_attr( $nombre ); ?>">Cotizar este plan</a>
    <a class="btn wp-wa" href="<?php echo esc_url( wpk_wa( 'Hola WorldPeak, quiero información del plan ' . $nombre ) ); ?>" target="_blank" rel="noopener">Preguntar por WhatsApp</a>
  </div>
  <p class="wp-nota">Valores publicados por WorldPeak, sujetos a disponibilidad. Confírmelos al cotizar.</p>
</template>
	<?php
	endforeach;
	return ob_get_clean();
} );

/* ------------------------------------------------------------ Asesor 24/7 */

add_action( 'rest_api_init', function () {
	register_rest_route( 'worldpeak/v1', '/chat', array(
		'methods'             => 'POST',
		'permission_callback' => '__return_true',
		'callback'            => 'wpk_chat',
	) );
} );

function wpk_ip_visitante() {
	foreach ( array( 'HTTP_CF_CONNECTING_IP', 'HTTP_X_FORWARDED_FOR', 'REMOTE_ADDR' ) as $k ) {
		if ( ! empty( $_SERVER[ $k ] ) ) {
			$ip = trim( explode( ',', sanitize_text_field( wp_unslash( $_SERVER[ $k ] ) ) )[0] );
			if ( filter_var( $ip, FILTER_VALIDATE_IP ) ) {
				return $ip;
			}
		}
	}
	return '';
}

function wpk_chat( WP_REST_Request $r ) {
	$cuerpo   = $r->get_json_params();
	$mensajes = is_array( $cuerpo ) && isset( $cuerpo['mensajes'] ) && is_array( $cuerpo['mensajes'] ) ? $cuerpo['mensajes'] : array();
	if ( ! $mensajes ) {
		return new WP_REST_Response( array( 'error' => 'Envíe al menos un mensaje.' ), 400 );
	}
	$limpios = array();
	foreach ( array_slice( $mensajes, -12 ) as $m ) {
		if ( is_array( $m ) && isset( $m['texto'] ) ) {
			$limpios[] = array(
				'rol'   => ( isset( $m['rol'] ) && 'assistant' === $m['rol'] ) ? 'assistant' : 'user',
				'texto' => mb_substr( (string) $m['texto'], 0, 1200 ),
			);
		}
	}
	$sesion = isset( $cuerpo['sesion'] ) ? substr( preg_replace( '/[^A-Za-z0-9-]/', '', (string) $cuerpo['sesion'] ), 0, 36 ) : '';
	// Fecha en que el visitante respondió «Sí, autorizo» a la política de datos (prueba de la autorización).
	$autorizo = isset( $cuerpo['autorizo_datos'] ) ? substr( preg_replace( '/[^0-9TZ:.+-]/', '', (string) $cuerpo['autorizo_datos'] ), 0, 40 ) : '';
	$cab    = array(
		'Content-Type' => 'application/json',
		'Referer'      => home_url( '/' ),
	);
	$ip = wpk_ip_visitante();
	if ( $ip ) {
		$cab['X-Forwarded-For'] = $ip;
	}
	$resp = wp_remote_post( WPK_ASESOR, array(
		'timeout' => 45,
		'headers' => $cab,
		'body'    => wp_json_encode( array(
			'mensajes' => $limpios,
			'contexto' => 'muestra:worldpeak',
			'sesion'   => $sesion,
			'autorizo_datos' => $autorizo,
		) ),
	) );
	$falla = array( 'error' => 'No pude responder ahora mismo. Escríbanos al WhatsApp 323 497 2854.' );
	if ( is_wp_error( $resp ) ) {
		return new WP_REST_Response( $falla, 502 );
	}
	$codigo = (int) wp_remote_retrieve_response_code( $resp );
	$datos  = json_decode( wp_remote_retrieve_body( $resp ), true );
	if ( ! is_array( $datos ) ) {
		return new WP_REST_Response( $falla, 502 );
	}
	return new WP_REST_Response( $datos, $codigo ? $codigo : 502 );
}

/* ------------------------- Que el navegador no guarde la página vieja */

/**
 * Hostinger manda el HTML con «max-age» de una semana y el navegador no vuelve a
 * pedirlo: los cambios no se ven en el enlace limpio. Las páginas se revalidan
 * siempre; las fotos, estilos y scripts siguen en caché (llevan ?ver=).
 */
add_action( 'send_headers', function () {
	if ( is_admin() || wp_doing_ajax() || ( defined( 'REST_REQUEST' ) && REST_REQUEST ) ) {
		return;
	}
	header( 'Cache-Control: no-cache, must-revalidate, max-age=0', true );
	header_remove( 'Expires' );
}, 99 );

/* ------------------------------- Cambios de texto al actualizar el tema */

/**
 * Cambios que cada versión le aplica a la página «Inicio» (una sola vez).
 * Texto => texto, o 'seccion:ID' => archivo de inc/ con la sección completa nueva.
 */
function wpk_cambios() {
	return array(
		'1.0.1' => array( 'Descubre. Viaja. Conecta.' => 'Descubre · Viaja · Conecta' ),
		'1.0.2' => array( 'seccion:pass' => 'seccion-pass.html' ),
		'1.0.9' => array( '<li>Viajes personalizados y salidas programadas.</li></ul>' => '<li>Viajes personalizados y salidas programadas.</li><li>Caminatas y senderismo.</li></ul>' ),
	);
}

/**
 * Fotos de planes que cada versión cambia (plan => archivo de assets/). No toca
 * un plan que ya tenga «Imagen destacada» puesta en el escritorio.
 */
function wpk_fotos() {
	return array(
		'1.0.9' => array( 'arboletes' => 'arboletes.jpg' ),
	);
}

function wpk_aplicar( $c, $reemplazos ) {
	foreach ( $reemplazos as $de => $a ) {
		if ( 0 === strpos( $de, 'seccion:' ) ) {
			$sec   = preg_quote( substr( $de, 8 ), '#' );
			$nueva = file_get_contents( get_template_directory() . '/inc/' . $a );
			if ( false !== $nueva ) {
				$c = preg_replace( '#<section id="' . $sec . '"[^>]*>.*?</section>#s', trim( $nueva ), $c, 1 );
			}
		} else {
			$c = str_replace( $de, $a, $c );
		}
	}
	return $c;
}

add_action( 'init', function () {
	$hecha = (string) get_option( 'wpk_version', '1.0.0' );
	if ( version_compare( $hecha, WPK_VER, '>=' ) ) {
		return;
	}
	$id = (int) get_option( 'wpk_pagina_inicio' );
	$p  = $id ? get_post( $id ) : null;
	if ( $p ) {
		$c = $p->post_content;
		foreach ( wpk_cambios() as $ver => $reemplazos ) {
			if ( version_compare( $hecha, $ver, '<' ) ) {
				$c = wpk_aplicar( $c, $reemplazos );
			}
		}
		if ( $c !== $p->post_content ) {
			kses_remove_filters();
			wp_update_post( array( 'ID' => $id, 'post_content' => wp_slash( $c ) ) );
			kses_init();
		}
	}
	foreach ( wpk_fotos() as $ver => $fotos ) {
		if ( version_compare( $hecha, $ver, '>=' ) ) {
			continue;
		}
		foreach ( $fotos as $slug => $archivo ) {
			$pl = get_posts( array( 'post_type' => 'wpk_plan', 'name' => $slug, 'post_status' => 'any', 'numberposts' => 1 ) );
			if ( $pl && ! has_post_thumbnail( $pl[0]->ID ) ) {
				update_post_meta( $pl[0]->ID, 'wpk_foto', get_template_directory_uri() . '/assets/' . $archivo . '?v=' . $ver );
			}
		}
	}
	update_option( 'wpk_version', WPK_VER );
}, 20 );

/* ------------------------------------------- Al activar el tema (una vez) */

add_action( 'after_switch_theme', 'wpk_instalar' );

function wpk_instalar() {
	if ( function_exists( 'kses_remove_filters' ) ) {
		kses_remove_filters();
	}
	update_option( 'blogname', 'WorldPeak Travel Agency' );
	update_option( 'blogdescription', 'Viaja fácil, seguro y a tu medida' );
	update_option( 'timezone_string', 'America/Bogota' );

	// Página «Inicio» con los bloques de la página.
	$inicio = (int) get_option( 'wpk_pagina_inicio' );
	if ( ! $inicio || ! get_post( $inicio ) ) {
		$html   = file_get_contents( get_template_directory() . '/inc/inicio.html' );
		$inicio = wp_insert_post( array(
			'post_type'    => 'page',
			'post_status'  => 'publish',
			'post_title'   => 'Inicio',
			'post_name'    => 'inicio',
			'post_content' => wp_slash( $html ),
		) );
		if ( $inicio && ! is_wp_error( $inicio ) ) {
			update_option( 'wpk_pagina_inicio', $inicio );
		}
	}
	if ( $inicio && ! is_wp_error( $inicio ) ) {
		update_option( 'show_on_front', 'page' );
		update_option( 'page_on_front', $inicio );
	}

	// Planes de la página de muestra (solo si todavía no hay ninguno).
	register_post_type( 'wpk_plan', array( 'public' => false ) );
	$hay = get_posts( array( 'post_type' => 'wpk_plan', 'post_status' => 'any', 'numberposts' => 1, 'fields' => 'ids' ) );
	if ( ! $hay ) {
		$planes = json_decode( file_get_contents( get_template_directory() . '/inc/planes.json' ), true );
		foreach ( (array) $planes as $p ) {
			$id = wp_insert_post( array(
				'post_type'    => 'wpk_plan',
				'post_status'  => 'publish',
				'post_title'   => $p['titulo'],
				'post_name'    => $p['slug'],
				'menu_order'   => (int) $p['orden'],
				'post_content' => wp_slash( $p['contenido'] ),
			) );
			if ( ! $id || is_wp_error( $id ) ) {
				continue;
			}
			update_post_meta( $id, 'wpk_tipo', $p['tipo'] );
			update_post_meta( $id, 'wpk_regional', $p['regional'] ? '1' : '' );
			update_post_meta( $id, 'wpk_resumen', $p['resumen'] );
			update_post_meta( $id, 'wpk_incluye_corto', $p['incluye_corto'] );
			update_post_meta( $id, 'wpk_foto', $p['foto'] );
			update_post_meta( $id, 'wpk_desde', $p['desde'] );
			update_post_meta( $id, 'wpk_desde_sub', $p['desde_sub'] );
			update_post_meta( $id, 'wpk_fechas', $p['fechas'] );
		}
	}
	if ( function_exists( 'kses_init' ) ) {
		kses_init();
	}
}
