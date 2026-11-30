"""Regla de Edison (29-nov-2026): no volver a escribir a quien se le venció la
prueba gratis ni a quien se dio de baja."""
from datetime import date, datetime, timedelta

from webapp import app
from src.auth import db, SuscripcionLector
from src.prospectos import BajaCorreo
from src import gerente


def test_campana_excluye_vencidos_y_bajas():
    pref = "novenc_"
    with app.app_context():
        SuscripcionLector.query.filter(
            SuscripcionLector.licencia.like(f"{pref}%")).delete(synchronize_session=False)
        BajaCorreo.query.filter(BajaCorreo.email.like(f"{pref}%")).delete(synchronize_session=False)
        db.session.commit()
        hoy = date.today()

        def sub(nombre, plan, vence, activa=True):
            return SuscripcionLector(licencia=pref + nombre, email=f"{pref}{nombre}@test.co",
                                     plan=plan, activa=activa, vence=vence, creado=datetime.utcnow())
        db.session.add_all([
            sub("vigente", "prueba", hoy + timedelta(days=10)),
            sub("vencida", "prueba", hoy - timedelta(days=5)),
            sub("pagado", "pro_mensual", hoy + timedelta(days=20)),
            sub("baja", "prueba", hoy + timedelta(days=10)),
            # se le venció la prueba pero después pagó → sí se le escribe
            SuscripcionLector(licencia=pref + "volvio_p", email=f"{pref}volvio@test.co", plan="prueba",
                              activa=True, vence=hoy - timedelta(days=40), creado=datetime.utcnow()),
            SuscripcionLector(licencia=pref + "volvio_ok", email=f"{pref}volvio@test.co", plan="pro_mensual",
                              activa=True, vence=hoy + timedelta(days=20), creado=datetime.utcnow()),
        ])
        db.session.add(BajaCorreo(email=f"{pref}baja@test.co"))
        db.session.commit()

        dest = set(gerente.destinatarios_campana("contadores"))
        assert f"{pref}vigente@test.co" in dest
        assert f"{pref}pagado@test.co" in dest
        assert f"{pref}volvio@test.co" in dest
        assert f"{pref}vencida@test.co" not in dest
        assert f"{pref}baja@test.co" not in dest
