"""Optional real-browser integration test. Run from the project root."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

COMMAND = [sys.executable, "-m", "tracefold"]


def exercise(page, url, temp):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    expect(page.locator("#title")).to_have_text("Rotor vibration")
    expect(page.locator("#comparison tbody tr")).to_have_count(5)
    for chart in ("waveform", "residual", "heat"):
        canvas = page.locator("#" + chart)
        assert canvas.evaluate("el => el.toDataURL().length > 5000")
    page.locator("#snr").press("ArrowRight")
    expect(page.locator("#snr")).to_be_focused()
    expect(page.locator("#db")).to_have_text("4 dB")
    page.keyboard.press("ArrowLeft")
    expect(page.locator("#snr")).to_be_focused()
    expect(page.locator("#db")).to_have_text("3 dB")
    page.locator("#zoom").select_option("0.25")
    page.locator("#offset").press("End")
    expect(page.locator("#window")).to_contain_text("1.750")
    page.locator("#spectrum").select_option("clean")
    page.locator("#heat").hover()
    expect(page.locator(".tip:visible")).to_contain_text("Hz")
    page.locator("#raw").click()
    expect(page.locator("#raw")).to_have_attribute("aria-pressed", "false")
    page.locator("#signal").select_option("impact")
    expect(page.locator("#title")).to_have_text("Impact response")
    page.locator("#noise").select_option("spikes")
    page.locator("#method").select_option("median")
    expect(page.locator("#details")).to_contain_text("Median")
    page.locator("#tune").click()
    expect(page.locator("#scores")).to_be_visible(timeout=15000)
    page.locator("#scores").click()
    expect(page.locator(".winner")).to_have_count(4)
    page.keyboard.press("Escape")
    with page.expect_download() as download:
        page.locator("#export").click()
    preset = temp / "preset.json"
    download.value.save_as(preset)
    cfg = json.loads(preset.read_text())
    assert cfg["median"] == 5 and cfg["noise"] == "spikes"
    page.locator("#bench").click()
    page.locator("#run").click()
    expect(page.locator("#records tbody tr")).to_have_count(8)
    with page.expect_download() as download:
        page.locator("#saveReport").click()
    report = json.loads(download.value.path().read_text())
    replay = json.loads(subprocess.check_output([*COMMAND, "benchmark", "--preset", preset]))
    assert report["summary"] == replay["summary"] and "validation" in report
    page.locator("#reset").click()
    expect(page.locator("#report")).to_be_hidden()
    page.locator("#file").set_input_files(preset)
    expect(page.locator("#status")).to_have_text("Preset loaded.")
    page.reload()
    expect(page.locator("#title")).to_have_text("Impact response")
    expect(page.locator("#setting")).to_have_value("5")
    page.locator("#file").set_input_files(dict(name="bad.json", mimeType="application/json",
                                               buffer=b'{"seed":false}'))
    expect(page.locator("#status")).to_contain_text("complete Tracefold preset")
    expect(page.locator("#title")).to_have_text("Impact response")
    for width in (390, 768, 1024):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors


if __name__ == "__main__":
    server = subprocess.Popen([*COMMAND, "serve", "--port", "0"],
                              stdout=subprocess.PIPE, text=True)
    try:
        url = server.stdout.readline().strip().split()[-1]
        with sync_playwright() as p, TemporaryDirectory() as tmp:
            browser = p.chromium.launch(executable_path=shutil.which("chromium"))
            exercise(browser.new_page(), url, Path(tmp))
            browser.close()
        print("Browser smoke passed")
    finally:
        server.terminate()
        server.wait(timeout=10)
