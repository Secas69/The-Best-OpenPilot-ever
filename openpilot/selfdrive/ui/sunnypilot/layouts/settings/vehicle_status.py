"""
Copyright (c) 2021-, Haibin Wen, sunnypilot, and a number of other contributors.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.

Developer > Vehicle Status: live scrollable status screen with colored status tiles, a top-down car
diagram for parking sensors and blind spots, compact section rows and a dimmed Unreliable section.
"""
import time

import raylib_nb as rl

from openpilot.selfdrive.ui.sunnypilot.layouts.settings.vehicle_status_data import (
  CAR_BODY_HEIGHT, DIAGRAM_CAPTION_HEIGHT, DIAGRAM_HEIGHT, SENSOR_BOX_HEIGHT, BlindSpot, ParkSensors, Section, Severity, Tile,
  VehicleStatus, collect_vehicle_status, das_blind_spot_severity, das_blind_spot_text, diagram_layout, distribute,
  park_sensor_severity, park_sensor_text,
)
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, TextAlignment, TextAlignmentVertical, gui_app
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.lib.scroll_panel import GuiScrollPanel
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.button import Button, ButtonStyle
from openpilot.system.ui.widgets.label import gui_label

REFRESH_INTERVAL = 0.2  # 5 Hz

OUTER_MARGIN = 80
PANEL_PADDING = 44
TITLE_HEIGHT = 84
TITLE_FONT_SIZE = 58
BUTTON_HEIGHT = 110
BUTTON_WIDTH = 300
BUTTON_GAP = 28

TILES_HEIGHT = 116
TILE_GAP = 18
TILE_RADIUS = 0.18

DIAGRAM_HEADER_HEIGHT = 52
DIAGRAM_BG = rl.Color(33, 33, 33, 255)
CAR_BODY_COLOR = rl.Color(54, 60, 72, 255)
CAR_LINE_COLOR = rl.Color(125, 136, 152, 255)
CAR_WINDOW_COLOR = rl.Color(31, 37, 46, 255)
SENSOR_BOX_COLOR = rl.Color(44, 44, 44, 255)
CAR_BODY_WIDTH = 210
SENSOR_ROW_HALF_WIDTH = 300
BLIND_MARKER_WIDTH = 66
BLIND_MARKER_HEIGHT = 104
BLIND_MARKER_GAP = 34

SECTION_HEADER_HEIGHT = 54
SECTION_NOTE_HEIGHT = 34
SECTION_ROW_HEIGHT = 50
SECTION_GAP = 20
SECTION_TITLE_FONT_SIZE = 38
SECTION_ROW_FONT_SIZE = 36
SECTION_NOTE_FONT_SIZE = 25

BACKGROUND_COLOR = rl.Color(27, 27, 27, 255)
TILE_BG_COLOR = rl.Color(41, 41, 41, 255)
TEXT_NORMAL = rl.Color(222, 222, 222, 255)
TEXT_DIM = rl.Color(128, 128, 128, 255)
SEPARATOR_COLOR = rl.Color(58, 58, 58, 255)

SEVERITY_COLORS = {
  Severity.OK: rl.Color(0, 241, 0, 255),
  Severity.WARN: rl.Color(255, 213, 0, 255),
  Severity.BAD: rl.Color(255, 69, 69, 255),
  Severity.INFO: TEXT_NORMAL,
  Severity.DIM: TEXT_DIM,
}


def _severity_color(severity: Severity) -> rl.Color:
  return SEVERITY_COLORS.get(severity, TEXT_NORMAL)


class VehicleStatusDialog(Widget):
  def __init__(self):
    super().__init__()
    self._scroll_panel = GuiScrollPanel()
    self._close_button = Button(tr("Close"), click_callback=gui_app.pop_widget, button_style=ButtonStyle.PRIMARY)
    self._child(self._close_button)
    self._status: VehicleStatus = collect_vehicle_status(ui_state.sm, ui_state.CP, ui_state.CP_SP, ui_state.is_metric)
    self._last_refresh = 0.0

  @property
  def covers_screen(self) -> bool:
    return True

  def show_event(self):
    super().show_event()
    self._scroll_panel.set_offset(0)
    self._refresh()

  def _refresh(self):
    self._status = collect_vehicle_status(ui_state.sm, ui_state.CP, ui_state.CP_SP, ui_state.is_metric)
    self._last_refresh = time.monotonic()

  def _update_state(self):
    if time.monotonic() - self._last_refresh >= REFRESH_INTERVAL:
      self._refresh()

  def _content_height(self, status: VehicleStatus) -> float:
    height = TILES_HEIGHT + SECTION_GAP + DIAGRAM_HEADER_HEIGHT + DIAGRAM_HEIGHT + SECTION_GAP
    for section in status.sections:
      height += SECTION_HEADER_HEIGHT
      if section.note:
        height += SECTION_NOTE_HEIGHT
      height += len(section.rows) * SECTION_ROW_HEIGHT
      height += SECTION_GAP
    return height

  def _render(self, rect: rl.Rectangle):
    dialog = rl.Rectangle(rect.x + OUTER_MARGIN, rect.y + OUTER_MARGIN,
                          rect.width - 2 * OUTER_MARGIN, rect.height - 2 * OUTER_MARGIN)
    rl.draw_rectangle_rounded(dialog, 0.03, 10, BACKGROUND_COLOR)

    content_x = dialog.x + PANEL_PADDING
    content_width = dialog.width - 2 * PANEL_PADDING

    title_rect = rl.Rectangle(content_x, dialog.y + 18, content_width, TITLE_HEIGHT - 18)
    gui_label(title_rect, tr("Vehicle Status"), TITLE_FONT_SIZE, rl.WHITE, FontWeight.BOLD,
              TextAlignment.LEFT, TextAlignmentVertical.MIDDLE, False)

    button_y = dialog.y + dialog.height - BUTTON_GAP - BUTTON_HEIGHT
    close_rect = rl.Rectangle(dialog.x + dialog.width - PANEL_PADDING - BUTTON_WIDTH, button_y, BUTTON_WIDTH, BUTTON_HEIGHT)

    scroll_top = dialog.y + 18 + TITLE_HEIGHT
    scroll_rect = rl.Rectangle(content_x, scroll_top, content_width,
                               button_y - BUTTON_GAP - scroll_top)
    content_height = self._content_height(self._status)
    offset = self._scroll_panel.update(scroll_rect, rl.Rectangle(scroll_rect.x, scroll_rect.y, scroll_rect.width, content_height))

    rl.begin_scissor_mode(int(scroll_rect.x), int(scroll_rect.y), int(scroll_rect.width), int(scroll_rect.height))
    self._render_content(content_x, scroll_rect.y + offset, content_width)
    rl.end_scissor_mode()

    self._close_button.render(close_rect)

    if rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE):
      gui_app.pop_widget()

  def _render_content(self, left: float, start_y: float, width: float):
    status = self._status
    y = start_y

    self._render_tiles(status.tiles, left, y, width)
    y += TILES_HEIGHT + SECTION_GAP

    y = self._render_diagram(status.park, status.blind, left, y, width)

    for section in status.sections:
      y = self._render_section(section, left, y, width)

  def _render_tiles(self, tiles: list[Tile], left: float, y: float, width: float):
    count = max(len(tiles), 1)
    tile_width = (width - TILE_GAP * (count - 1)) / count
    for index, tile in enumerate(tiles):
      x = left + index * (tile_width + TILE_GAP)
      tile_rect = rl.Rectangle(x, y, tile_width, TILES_HEIGHT)
      rl.draw_rectangle_rounded(tile_rect, TILE_RADIUS, 8, TILE_BG_COLOR)
      color = _severity_color(tile.severity)
      rl.draw_circle(int(x + 34), int(y + 34), 10, color)
      gui_label(rl.Rectangle(x + 52, y + 12, tile_width - 64, 44), tr(tile.label), 28, TEXT_DIM,
                FontWeight.NORMAL, TextAlignment.LEFT, TextAlignmentVertical.MIDDLE, False)
      gui_label(rl.Rectangle(x + 22, y + 56, tile_width - 36, 48), tile.value, 38, color,
                FontWeight.BOLD, TextAlignment.LEFT, TextAlignmentVertical.MIDDLE, True)

  def _render_diagram(self, park: ParkSensors, blind: BlindSpot, left: float, y: float, width: float) -> float:
    gui_label(rl.Rectangle(left, y, width, DIAGRAM_HEADER_HEIGHT), tr("Parking sensors and blind spot"),
              SECTION_TITLE_FONT_SIZE, rl.WHITE, FontWeight.BOLD, TextAlignment.LEFT, TextAlignmentVertical.MIDDLE, False)
    y += DIAGRAM_HEADER_HEIGHT

    diagram_rect = rl.Rectangle(left, y, width, DIAGRAM_HEIGHT)
    rl.draw_rectangle_rounded(diagram_rect, 0.08, 8, DIAGRAM_BG)

    bounds = diagram_layout()
    center_x = left + width / 2
    center_y = y + bounds.body_y + CAR_BODY_HEIGHT / 2

    self._render_car(center_x, center_y)
    self._render_parking_sensors(park, center_x, left, y + bounds.front_y, y + bounds.rear_y)
    self._render_blind_spots(blind, center_x, center_y)

    caption = tr("Distances in cm: - = clear, off = sensor off") if park.available else tr("Parking sensors: No data (Tesla HW1 only)")
    gui_label(rl.Rectangle(left + 24, y + bounds.caption_y, width - 48, DIAGRAM_CAPTION_HEIGHT),
              caption, SECTION_NOTE_FONT_SIZE, TEXT_DIM, FontWeight.NORMAL, TextAlignment.CENTER, TextAlignmentVertical.MIDDLE, True)

    return y + DIAGRAM_HEIGHT + SECTION_GAP

  def _render_car(self, center_x: float, center_y: float):
    body = rl.Rectangle(center_x - CAR_BODY_WIDTH / 2, center_y - CAR_BODY_HEIGHT / 2, CAR_BODY_WIDTH, CAR_BODY_HEIGHT)
    rl.draw_rectangle_rounded(body, 0.32, 14, CAR_BODY_COLOR)
    rl.draw_rectangle_rounded_lines_ex(body, 0.32, 14, 3, CAR_LINE_COLOR)

    windscreen = rl.Rectangle(center_x - 68, body.y + 32, 136, 58)
    rl.draw_rectangle_rounded(windscreen, 0.4, 10, CAR_WINDOW_COLOR)
    rear_window = rl.Rectangle(center_x - 62, body.y + body.height - 78, 124, 44)
    rl.draw_rectangle_rounded(rear_window, 0.4, 10, CAR_WINDOW_COLOR)

    mirror_size = rl.Rectangle(center_x - CAR_BODY_WIDTH / 2 - 30, body.y + 70, 30, 14)
    rl.draw_rectangle_rounded(mirror_size, 0.6, 6, CAR_LINE_COLOR)
    mirror_right = rl.Rectangle(center_x + CAR_BODY_WIDTH / 2, body.y + 70, 30, 14)
    rl.draw_rectangle_rounded(mirror_right, 0.6, 6, CAR_LINE_COLOR)

  def _render_parking_sensors(self, park: ParkSensors, center_x: float, left: float, front_y: float, rear_y: float):
    rows = ((park.front, front_y, tr("Front")), (park.rear, rear_y, tr("Rear")))
    for sensors, row_y, row_label in rows:
      if not sensors:
        continue
      gui_label(rl.Rectangle(left + 24, row_y, 120, SENSOR_BOX_HEIGHT), row_label, 24, TEXT_DIM,
                FontWeight.NORMAL, TextAlignment.LEFT, TextAlignmentVertical.MIDDLE, False)
      positions = distribute(len(sensors), center_x - SENSOR_ROW_HALF_WIDTH, center_x + SENSOR_ROW_HALF_WIDTH)
      box_width = min(88.0, (SENSOR_ROW_HALF_WIDTH * 2) / max(len(sensors), 1) - 12)
      for cm, pos in zip(sensors, positions, strict=True):
        color = _severity_color(park_sensor_severity(cm))
        box = rl.Rectangle(pos - box_width / 2, row_y, box_width, SENSOR_BOX_HEIGHT)
        rl.draw_rectangle_rounded(box, 0.22, 6, SENSOR_BOX_COLOR)
        rl.draw_rectangle_rounded_lines_ex(box, 0.22, 6, 2, color)
        gui_label(box, park_sensor_text(cm), 28, color, FontWeight.BOLD,
                  TextAlignment.CENTER, TextAlignmentVertical.MIDDLE, False)

  def _render_blind_spots(self, blind: BlindSpot, center_x: float, center_y: float):
    markers = ((blind.left, blind.das_left, blind.openpilot_available, center_x - CAR_BODY_WIDTH / 2 - BLIND_MARKER_GAP - BLIND_MARKER_WIDTH, "L"),
               (blind.right, blind.das_right, blind.openpilot_available, center_x + CAR_BODY_WIDTH / 2 + BLIND_MARKER_GAP, "R"))
    for detected, das_level, available, x, side in markers:
      marker_y = center_y - BLIND_MARKER_HEIGHT / 2 - 12
      box = rl.Rectangle(x, marker_y, BLIND_MARKER_WIDTH, BLIND_MARKER_HEIGHT)
      if available:
        color = _severity_color(Severity.BAD if detected else Severity.OK)
      else:
        color = TEXT_DIM
      text = side
      rl.draw_rectangle_rounded(box, 0.24, 8, SENSOR_BOX_COLOR)
      rl.draw_rectangle_rounded_lines_ex(box, 0.24, 8, 2, color)
      gui_label(box, text, 36, color, FontWeight.BOLD, TextAlignment.CENTER, TextAlignmentVertical.MIDDLE, False)

      das_text = f"DAS {das_blind_spot_text(das_level)}"
      das_color = _severity_color(das_blind_spot_severity(das_level))
      if blind.das_available:
        gui_label(rl.Rectangle(x - 34, marker_y + BLIND_MARKER_HEIGHT + 4, BLIND_MARKER_WIDTH + 68, 30),
                  das_text, 22, das_color, FontWeight.NORMAL, TextAlignment.CENTER, TextAlignmentVertical.MIDDLE, False)

  def _render_section(self, section: Section, left: float, y: float, width: float) -> float:
    dimmed = section.dimmed
    title_color = TEXT_DIM if dimmed else rl.WHITE
    gui_label(rl.Rectangle(left, y, width, SECTION_HEADER_HEIGHT), tr(section.title), SECTION_TITLE_FONT_SIZE,
              title_color, FontWeight.BOLD, TextAlignment.LEFT, TextAlignmentVertical.MIDDLE, False)
    y += SECTION_HEADER_HEIGHT

    if section.note:
      gui_label(rl.Rectangle(left, y, width, SECTION_NOTE_HEIGHT), tr(section.note), SECTION_NOTE_FONT_SIZE, TEXT_DIM,
                FontWeight.NORMAL, TextAlignment.LEFT, TextAlignmentVertical.MIDDLE, True)
      y += SECTION_NOTE_HEIGHT

    label_width = width * 0.45
    value_width = width - label_width
    for row in section.rows:
      label_color = TEXT_DIM if dimmed else TEXT_NORMAL
      value_color = TEXT_DIM if dimmed else _severity_color(row.severity)
      gui_label(rl.Rectangle(left, y, label_width, SECTION_ROW_HEIGHT), tr(row.label), SECTION_ROW_FONT_SIZE,
                label_color, FontWeight.NORMAL, TextAlignment.LEFT, TextAlignmentVertical.MIDDLE, True)
      gui_label(rl.Rectangle(left + label_width, y, value_width, SECTION_ROW_HEIGHT), row.value, SECTION_ROW_FONT_SIZE,
                value_color, FontWeight.NORMAL, TextAlignment.RIGHT, TextAlignmentVertical.MIDDLE, True)
      rl.draw_line(int(left), int(y + SECTION_ROW_HEIGHT), int(left + width), int(y + SECTION_ROW_HEIGHT), SEPARATOR_COLOR)
      y += SECTION_ROW_HEIGHT

    return y + SECTION_GAP
