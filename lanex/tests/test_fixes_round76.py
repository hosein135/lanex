# Copyright 2026 LanEx Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Round-76 correctness locks — a "the status is a lie" bug.

  * (#1 — GDS3D removal vs. detection: GDS3D went on 2026-12-01.)
  * #2 — the Desktop-layout-viewers block probed HOST binaries only, so
    KLayout/Magic read "not found" on the appliance, where they ship in the
    pulled LibreLane image and the Layout tab launches them from there.
"""

from pathlib import Path

_STATIC = Path(__file__).resolve().parents[1] / "server" / "static"


def test_desktop_viewer_badges_count_the_container_image():
    # KLayout/Magic ship in the image; a host-only probe called them "not found"
    # while the Layout tab launched them fine.
    js = (_STATIC / "modules" / "tools.js").read_text(encoding="utf-8")
    body = js.split("async function renderDesktopViewers")[1].split("\n}")[0]
    assert "in_container" in body and "image_present" in body
    assert "in container image" in body
    # The block is painted from the same probe result as the tool grid.
    assert "renderDesktopViewers(info);" in js

