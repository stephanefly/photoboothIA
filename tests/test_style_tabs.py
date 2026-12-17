"""Styles opérateur : persistance, isolation et parcours invité sans appel API."""
import json

import pytest
from PySide6.QtWidgets import QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton, QTextEdit

from myselfieai.ai_test_ui import AITestDialog
from myselfieai.app import BoothWindow
from myselfieai.config import Settings
from myselfieai.images import demo_photo
from myselfieai.settings_ui import SettingsDialog
from myselfieai.style_catalog import FIXED_STYLE_PROMPTS
from test_app import wait_until


def test_legacy_prompt_is_preserved_as_a_personal_style(qt_app, tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"prompt": "Mon manga personnalisé"}))
    settings = Settings.load(tmp_path)
    dialog = SettingsDialog(settings)
    try:
        assert settings.configured_styles()["Manga"] == FIXED_STYLE_PROMPTS["Manga"]
        row = dialog.style_editors[0]
        assert row.name.text() == "Manga (personnalisé)"
        assert row.prompt.toPlainText() == "Mon manga personnalisé"
        assert not row.availability.isChecked()
    finally:
        dialog.close()


def test_personal_group_and_style_can_be_added_edited_and_reloaded(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr("myselfieai.settings_ui.data_dir", lambda: tmp_path)
    monkeypatch.setattr("myselfieai.config.data_dir", lambda: tmp_path)
    settings = Settings(output_dir=str(tmp_path / "photos"))
    dialog = SettingsDialog(settings)
    names = iter(("Mariages", "Rétro"))
    monkeypatch.setattr(QInputDialog, "getText", lambda *args: (next(names), True))
    dialog.add_group_button.click()
    assert dialog.personal_group_picker.currentText() == "Mariages"
    dialog.add_style_button.click()
    row = dialog.style_editors[-1]
    row.name.setText("Années 80")
    row.prompt.setPlainText("Portrait rétro avec couleurs néon.")
    assert dialog.personal_groups["Mariages"].tabText(0) == "Années 80"
    dialog.copies.setValue(3)
    dialog.openai_model.setText("modele-choisi")
    dialog.openai_quality.setCurrentIndex(dialog.openai_quality.findData("high"))
    dialog.save()
    assert dialog.result() == dialog.DialogCode.Accepted
    loaded = Settings.load(tmp_path)
    assert loaded.style_prompts["Années 80"] == "Portrait rétro avec couleurs néon."
    assert loaded.style_groups == {"Mes styles": [], "Mariages": ["Années 80"]}
    assert loaded.openai_model == "modele-choisi" and loaded.openai_quality == "high"
    assert loaded.copies == 3 and loaded.output_dir == settings.output_dir
    assert not settings.style_prompts  # La copie originale n’a pas été modifiée.
    before = (tmp_path / "settings.json").read_bytes()
    reopened = SettingsDialog(loaded)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    reopened.remove_style(reopened.style_editors[0])
    assert reopened.collect().configured_styles() == dict(FIXED_STYLE_PROMPTS)
    reopened.reject()
    assert (tmp_path / "settings.json").read_bytes() == before
    assert list(loaded.style_prompts) == ["Années 80"]


@pytest.mark.parametrize("name,prompt", [("MANGA", "ok"), ("GTA VI", "ok"), ("", "ok"), ("Rétro", " ")])
def test_invalid_styles_cannot_be_collected(qt_app, name, prompt):
    dialog = SettingsDialog(Settings())
    try:
        dialog.add_style(name, prompt)
        with pytest.raises(ValueError):
            dialog.collect()
    finally:
        dialog.close()


def test_test_button_uses_its_style_and_shared_unsaved_openai_settings(qt_app, tmp_path, monkeypatch):
    opened = []
    prompts = []

    class NonBlockingTestDialog(AITestDialog):
        def exec(self):
            opened.append(self)

    class FakeProvider:
        def transform(self, photo, prompt):
            prompts.append(prompt)
            return photo

    monkeypatch.setattr("myselfieai.settings_ui.AITestDialog", NonBlockingTestDialog)
    monkeypatch.setattr("myselfieai.settings_ui.get_api_key", lambda provider: "")
    monkeypatch.setattr("myselfieai.workflow.make_provider", lambda *args: FakeProvider())
    dialog = SettingsDialog(Settings(ai_provider="openai", output_dir=str(tmp_path / "photos")))
    try:
        row = dialog.add_style("Rétro", "Premier prompt")
        row.name.setText("Années 80")
        row.prompt.setPlainText("Mon prompt rétro")
        row.availability.setChecked(False)
        dialog.key.setText("test-key")
        dialog.openai_model.setText("modele-test")
        next(b for b in row.page.findChildren(QPushButton) if b.text().startswith("Tester")).click()
        preview = opened[0]
        assert any(label.text() == "Essai du style « Années 80 »" for label in preview.findChildren(QLabel))
        assert preview.settings.openai_model == "modele-test" and preview.key == "test-key"
        photo = tmp_path / "photo.jpg"
        demo_photo().save(photo)
        preview.set_photo(photo)
        assert preview.generate_button.text() == "Lancer la transformation"
        assert preview.generate_button.text() in preview.status.text()
        preview.generate_button.click()
        wait_until(qt_app, lambda: preview.job is None)
        assert prompts == ["Mon prompt rétro"]
        assert preview.session.transformed.exists()
    finally:
        dialog.close()


def test_guest_style_reaches_transformation_and_manual_retry(qt_app, tmp_path, monkeypatch):
    prompts = []

    class FakeProvider:
        def transform(self, photo, prompt):
            prompts.append(prompt)
            if len(prompts) == 1:
                raise RuntimeError("Échec de test")
            return photo

    monkeypatch.setattr("myselfieai.workflow.make_provider", lambda *args: FakeProvider())
    window = BoothWindow(Settings(output_dir=str(tmp_path), auto_transform=True,
                                  style_prompts={"Années 80": "rétro"}))
    try:
        window.show()
        window.begin()
        next(control for control in window.style_buttons if control.accessibleName() == "Années 80").click()
        wait_until(qt_app, lambda: window.shutter_button.isEnabled())
        # Déclenchement immédiat sans attendre le compte à rebours.
        window.camera_thread.shutter.set()
        wait_until(qt_app, lambda: window.page_name == "result" and not window.jobs)
        assert window.session.ai_error
        assert prompts == ["rétro"]
        window.settings.style_prompts["Années 80"] = "Autre texte après la capture"
        window.settings.prompt = "Autre prompt principal"
        window.retry_ai.click()
        wait_until(qt_app, lambda: window.page_name == "result" and not window.jobs)
        assert prompts == ["rétro", "rétro"]
        assert window.session.final.exists()
    finally:
        window.close()


def test_many_guest_styles_are_scrollable(qt_app):
    window = BoothWindow(Settings(style_prompts={f"Style {i}": f"Prompt {i}" for i in range(12)}))
    try:
        window.resize(900, 650)
        window.show()
        window.begin()
        qt_app.processEvents()
        assert len(window.style_buttons) == 12 + len(FIXED_STYLE_PROMPTS)
        assert window.choice_scroll.verticalScrollBar().maximum() > 0
    finally:
        window.close()


def test_style_activation_is_saved_and_filters_guest_choices(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr("myselfieai.settings_ui.data_dir", lambda: tmp_path)
    monkeypatch.setattr("myselfieai.config.data_dir", lambda: tmp_path)
    dialog = SettingsDialog(Settings())
    assert [dialog.ai_tabs.tabText(i) for i in range(dialog.ai_tabs.count())] == [
        "Moteur", "Styles fixes", "Styles personnels",
    ]
    availability = dialog.fixed_availability["GTA 6"]
    assert availability.isChecked()
    availability.click()
    dialog.save()
    assert dialog.result() == dialog.DialogCode.Accepted

    loaded = Settings.load(tmp_path)
    assert loaded.disabled_styles == ["GTA 6"]
    assert loaded.configured_styles()["GTA 6"] == FIXED_STYLE_PROMPTS["GTA 6"]
    window = BoothWindow(loaded)
    reopened = SettingsDialog(loaded)
    try:
        assert [control.accessibleName() for control in window.style_buttons] == [
            "Manga", "Voguebooth", "Bal royal — Bridgerton",
        ]
        window.start_camera(True, "GTA 6")
        assert window.camera_thread is None

        availability = reopened.fixed_availability["GTA 6"]
        assert availability.text() == "Désactivé"
        availability.click()
        reopened.save()
        window.settings = Settings.load(tmp_path)
        window.refresh_settings()
        assert [control.accessibleName() for control in window.style_buttons] == list(FIXED_STYLE_PROMPTS)
    finally:
        reopened.close()
        window.close()


@pytest.mark.parametrize("mode", ["choix", "manga"])
def test_disabling_all_styles_falls_back_to_classic(qt_app, monkeypatch, mode):
    settings = Settings(mode=mode, disabled_styles=list(FIXED_STYLE_PROMPTS))
    settings.validate()
    window = BoothWindow(settings)
    started = []
    monkeypatch.setattr(window, "start_camera", started.append)
    try:
        window.begin()
        assert not window.style_buttons
        assert started == [False]
    finally:
        window.close()


def test_fixed_styles_show_exact_names_and_read_only_prompts(qt_app):
    dialog = SettingsDialog(Settings())
    try:
        assert dialog.fixed_style_tabs.count() == 4
        for index, (name, prompt) in enumerate(FIXED_STYLE_PROMPTS.items()):
            page = dialog.fixed_style_tabs.widget(index)
            field = page.findChild(QLineEdit)
            text = page.findChild(QTextEdit)
            assert dialog.fixed_style_tabs.tabText(index) == field.text() == name
            assert field.isReadOnly() and text.isReadOnly() and text.toPlainText() == prompt
            assert not any("Supprimer" in button.text() for button in page.findChildren(QPushButton))
            text.setPlainText("Modification forcée hors interface")
        assert dialog.collect().configured_styles() == dict(FIXED_STYLE_PROMPTS)
    finally:
        dialog.close()


def test_test_style_ignores_other_unfinished_drafts(qt_app, monkeypatch):
    opened = []

    class FakeTest:
        def __init__(self, settings, key, parent, *, style_name):
            opened.append((settings, key))

        def exec(self):
            pass

    monkeypatch.setattr("myselfieai.settings_ui.AITestDialog", FakeTest)
    monkeypatch.setattr("myselfieai.settings_ui.get_api_key", lambda provider: "stored-test-key")
    dialog = SettingsDialog(Settings())
    try:
        dialog.add_style("Brouillon", "")
        dialog.openai_quality.setCurrentIndex(dialog.openai_quality.findData("high"))
        dialog.open_ai_test("Voguebooth")
        tested, key = opened[0]
        assert tested.prompt == FIXED_STYLE_PROMPTS["Voguebooth"]
        assert tested.openai_quality == "high" and key == "stored-test-key"
        with pytest.raises(ValueError):
            dialog.collect()  # Enregistrer exige toujours la validité de tous les styles.
    finally:
        dialog.close()


def test_explicit_saved_styles_are_authoritative(tmp_path):
    styles = {"Années 80": "Mon style rétro"}
    settings = Settings(style_prompts=styles, prompt="Ancien champ compatible", ai_provider="local",
                        webcam_index=2, copies=4, openai_quality="high")
    settings.save(tmp_path)
    loaded = Settings.load(tmp_path)
    assert loaded.available_styles() == {**FIXED_STYLE_PROMPTS, **styles}
    assert loaded.prompt == "Ancien champ compatible" and loaded.ai_provider == "local"
    assert loaded.webcam_index == 2 and loaded.copies == 4 and loaded.openai_quality == "high"


def test_switching_engines_saves_selection_and_preserves_openai_fields(qt_app, tmp_path, monkeypatch):
    stored = []
    monkeypatch.setattr("myselfieai.config.data_dir", lambda: tmp_path)
    monkeypatch.setattr("myselfieai.settings_ui.data_dir", lambda: tmp_path)
    monkeypatch.setattr("myselfieai.settings_ui.get_api_key", lambda provider: "")
    monkeypatch.setattr("myselfieai.settings_ui.save_api_key", lambda key, provider: stored.append((key, provider)))
    monkeypatch.setattr("myselfieai.settings_ui.local_ready", lambda: False)
    settings = Settings(ai_provider="openai")
    dialog = SettingsDialog(settings)
    dialog.openai_model.setText("modele-personnalise")
    dialog.openai_quality.setCurrentIndex(dialog.openai_quality.findData("high"))
    dialog.key.setText("fake-openai-key")
    dialog.provider.setCurrentIndex(dialog.provider.findData("local"))
    dialog.provider.setCurrentIndex(dialog.provider.findData("openai"))
    assert dialog.key.text() == "fake-openai-key" and dialog.key.isEnabled()
    dialog.provider.setCurrentIndex(dialog.provider.findData("local"))
    dialog.save()
    assert dialog.result() == dialog.DialogCode.Accepted
    assert stored == [("fake-openai-key", "openai")]
    loaded = Settings.load(tmp_path)
    assert loaded.ai_provider == "local" and settings.ai_provider == "openai"
    assert loaded.openai_model == "modele-personnalise" and loaded.openai_quality == "high"
    reopened = SettingsDialog(loaded)
    try:
        assert reopened.provider.currentData() == "local"
        before = (tmp_path / "settings.json").read_bytes()
        reopened.provider.setCurrentIndex(reopened.provider.findData("openai"))
        reopened.reject()
        assert loaded.ai_provider == "local" and (tmp_path / "settings.json").read_bytes() == before
    finally:
        reopened.close()


def test_fresh_install_includes_all_bundled_styles(tmp_path):
    settings = Settings.load(tmp_path)
    assert settings.available_styles() == dict(FIXED_STYLE_PROMPTS)


def test_upgrade_adds_missing_styles_and_preserves_custom_prompts(tmp_path):
    existing = {"Manga": "Mon manga", "GTA VI": "Mon GTA", "Maison Vista": "Mon style cinéma"}
    (tmp_path / "settings.json").write_text(json.dumps({
        "style_prompts": existing, "disabled_styles": ["GTA VI"], "bundled_styles_version": 1,
    }))

    settings = Settings.load(tmp_path)
    assert settings.style_prompts == {
        "Maison Vista": "Mon style cinéma", "Manga (personnalisé)": "Mon manga", "GTA 6 (personnalisé)": "Mon GTA",
    }
    assert settings.disabled_styles == ["GTA 6", "Manga (personnalisé)", "GTA 6 (personnalisé)"]
    settings.save(tmp_path)
    reloaded = Settings.load(tmp_path)
    assert list(reloaded.available_styles()) == [
        "Manga", "Voguebooth", "Bal royal — Bridgerton", "Maison Vista",
    ]
    assert reloaded.style_prompts == settings.style_prompts
