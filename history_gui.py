import sys
from pathlib import Path
import pandas as pd
import numpy as np
import ctypes
import pyqtgraph as pg

from pyqtgraph.Qt import QtGui
from pyqtgraph.Qt.QtCore import Qt, QFileSystemWatcher, QTimer
from pyqtgraph.Qt.QtWidgets import (
    QApplication,
    QMainWindow,
    QPushButton,
    QHBoxLayout,
    QVBoxLayout,
    QComboBox,
    QWidget,
    QMessageBox
)

WINDOW_SIZE_X = 1000
WINDOW_SIZE_Y = 600
DIRECTORY = r"Y:\project\agkarsch\Electrons_Cala"
# DIRECTORY = r"D:\My Drive\MSc\hiwi\history_gui"
PROD_IMAGE = r"C:\tango-root\tangolib\tango-logos\production-png\history_gui.png"

# Windows Icon
myappid = 'lmucala.history'
ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)

# --- VIEW ---

class YSyncedViewBox(pg.ViewBox):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._is_canvas = False
        self._is_user_interacting = False  # True only during mouse drag or wheel zoom
        self._prev_range = None
        self._linked_vbs = []
        self.sigYRangeChanged.connect(self._yChanged)

    def _yChanged(self, emitter, new_range):
        # sigYRangeChanged loads upon creation of vb; this init y range to compare with later ones
        if not self._prev_range:
            self._prev_range = tuple(new_range)
            return
        
        prev_min, prev_max = self._prev_range
        new_min, new_max = new_range
        self._prev_range = tuple(new_range)

        prev_height = prev_max - prev_min
        new_height = new_max - new_min

        if self._is_canvas:
            scale = new_height / prev_height
            prev_center = (prev_min + prev_max) / 2
            new_center = (new_min + new_max) / 2
            shift_frac = (new_center - prev_center) / prev_height

            for linked_vb in self._linked_vbs:
                vb_prev_min, vb_prev_max = linked_vb.viewRange()[1]
                vb_prev_center = (vb_prev_min + vb_prev_max) / 2
                vb_prev_height = vb_prev_max - vb_prev_min

                vb_new_height = vb_prev_height * scale
                vb_new_center = vb_prev_center + vb_prev_height * shift_frac

                vb_new_min = vb_new_center - vb_new_height / 2
                vb_new_max = vb_new_center + vb_new_height / 2

                linked_vb.setYRange(vb_new_min, vb_new_max, padding=0)
    
    def mouseDragEvent(self, event, axis=None):
        self._is_canvas = (axis is None)
        self._is_user_interacting = True
        super().mouseDragEvent(event, axis)
        self._is_canvas = False
        self._is_user_interacting = False
            
    
    def wheelEvent(self, event, axis=None):
        self._is_canvas = (axis is None)
        self._is_user_interacting = True
        super().wheelEvent(event, axis)
        self._is_canvas = False
        self._is_user_interacting = False

class PyPlotWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("History")
        self.resize(WINDOW_SIZE_X, WINDOW_SIZE_Y)

        self._generalLayout = QVBoxLayout()
        self._generalLayout.setSpacing(20)
        self._generalLayout.setContentsMargins(30, 30, 30, 30)

        centralWidget = QWidget(self)
        centralWidget.setLayout(self._generalLayout)
        self.setCentralWidget(centralWidget)

        self._createTopBar()
        self._createPlotWidget()

    def _createTopBar(self):
        self._top_layout = QHBoxLayout()

        self.refresh_button = QPushButton("Refresh")
        self.print_button = QPushButton("Print")
        self.live_button = QPushButton("▶  Play")
        self.live_button.setCheckable(True)
        self.dropdown_left = QComboBox()
        self.dropdown_right = QComboBox()

        self._top_layout.addWidget(self.dropdown_left, 2)
        self._top_layout.addStretch(1)
        self._top_layout.addWidget(self.refresh_button, 1)
        self._top_layout.addWidget(self.live_button, 1)
        self._top_layout.addWidget(self.print_button, 1)
        self._top_layout.addStretch(1)
        self._top_layout.addWidget(self.dropdown_right, 2)

        self._generalLayout.addLayout(self._top_layout)
    
    def setDropdownItems(self, items):
        left, right = self.dropdown_left.currentText(), self.dropdown_right.currentText()
        self.dropdown_left.clear()
        self.dropdown_right.clear()
        self.dropdown_left.addItems(["-- Select/Remove Left Data --"] + items)
        self.dropdown_right.addItems(["-- Select/Remove Right Data --"] + items)
        self.dropdown_left.setCurrentText(left)
        self.dropdown_right.setCurrentText(right)

    def getSelectedItem(self, side):
        return self.dropdown_left.currentText() if side == 'left' else self.dropdown_right.currentText()

    def _createPlotWidget(self):
        self.plot_widget = pg.PlotWidget(
            axisItems={'bottom': pg.DateAxisItem(orientation='bottom')},    # followup
            viewBox=YSyncedViewBox()
        ) 
        self.plot_widget.showGrid(x=True, y=True)
        self._generalLayout.addWidget(self.plot_widget)

        self._legend = self.plot_widget.addLegend()

        # makes vertical lines to highlight end of displayed history data (I add them in controller)
        left_pen = pg.mkPen({'color': 'y', 'width': 1, 'style': Qt.PenStyle.DashLine})
        right_pen = pg.mkPen({'color' : 'r', 'width' : 1, 'style': Qt.PenStyle.DotLine})
        self.left_line = pg.InfiniteLine(pen=left_pen)
        self.left_line.setVisible(False)
        self.right_line = pg.InfiniteLine(pen=right_pen)
        self.right_line.setVisible(False)

        self.p1 = self.plot_widget.plotItem
        self.vb1 = self.p1.vb
        self.follow_x = False   # True after a fit ("A" or first load), refreshes keep fitting X until the user pans/zooms
        self.vb1.sigXRangeChanged.connect(self._stopFollowX)

        self.p1.showAxis('right')
        self.p1.getAxis('right').setGrid(False)
        self.p1.setLabel('bottom', 'ShotTime')
        self.p1.addItem(self.left_line)
        self.p1.addItem(self.right_line)

        self.vb2 = pg.ViewBox()
        self.p1.scene().addItem(self.vb2)
        self.p1.getAxis('right').linkToView(self.vb2)
        self.vb2.setXLink(self.vb1)
        self.vb1._linked_vbs.append(self.vb2)
        
        self.vb1.setAutoVisible(y=True)
        self.vb2.setAutoVisible(y=True)
        self._updateResize()
        self.vb1.sigResized.connect(self._updateResize)
        # Overwrite clicking the small "A" button so it fits vb2's Y-axis and release continuous lock
        self.p1.autoBtn.clicked.connect(self._autoBtnClicked)

        # used PlotDataItem instead of plot() for efficient plotting with setData()
        self.curve1 = pg.PlotDataItem(
            pen=None, symbol='o', symbolPen=None, symbolSize=5, symbolBrush='y',
            clipToView=True, dynamicRangeLimit=None, autoDownsample=True
        )
        self.curve2 = pg.PlotDataItem(
            pen=None, symbol='o', symbolPen=None, symbolSize=5, symbolBrush='r',
            clipToView=True, dynamicRangeLimit=None, autoDownsample=True
        )
        self.vb1.addItem(self.curve1)
        self.vb2.addItem(self.curve2)

        # makes a dictionary of curves, lines etc for easier access in other classes
        self.sides = ['left', 'right']
        self.curves = {
            'left' : self.curve1,
            'right' : self.curve2
        }
        self.view_boxes = {
            'left' : self.vb1,
            'right' : self.vb2
        }
        self.lines = {
            'left' : self.left_line,
            'right' : self.right_line
        }

    def fitX(self):
        self.follow_x = True
        # one-shot X fit to the union of both curves (vb2 follows via the X-link); Y auto-range modes untouched
        bounds = [curve.getOriginalDataset()[0] for curve in self.curves.values()]
        bounds = [bound for bound in bounds if bound is not None and len(bound)]
        if bounds:
            self.vb1.setXRange(min(bound.min() for bound in bounds), max(bound.max() for bound in bounds))

    def _autoBtnClicked(self):
        self.fitX() # fitX() calls vb1.setXRange(...), setXRange has disableAutoRange=True; so, we don't get the padding bug
        self.vb2.enableAutoRange(axis=pg.ViewBox.YAxis) # vb1's autoRange is already called with pg's built-in autoBtnClicked

    def _stopFollowX(self, *args):
        if self.vb1._is_user_interacting:
            self.follow_x = False

    def _updateResize(self):
        # aligns vb2 to vb1's borders upon instantiation and resizing
        self.vb2.setGeometry(self.vb1.sceneBoundingRect())
        self.vb2.linkedViewChanged(self.vb1, self.vb2.XAxis)    # usual practice in pg for sync.
    
    def drawNewPlot(self, data_dict):
        self._legend.clear()

        for side in self.sides:
            if data_dict[side]:
                # makes sure the data isn't None, else wipes the screen
                self._setPlotData(side, data_dict)
                y_name = data_dict[side]['y_name']
                self.p1.setLabel(side, y_name)
                self._legend.addItem(self.curves[side], name=y_name)
            else:
                self.curves[side].clear()
                self.p1.setLabel(side, '') 
                # the reason I wipe the screen explicitly is to make selecting 'default' item clear the screen

    def updatePlot(self, data_dict):
        for side in self.sides:
            if data_dict[side]: 
                self._setPlotData(side, data_dict)

    def _setPlotData(self, side, data_dict):
        full_x = np.concatenate(data_dict[side]['x_list'])
        full_y = np.concatenate(data_dict[side]['y_list'])

        self.curves[side].setData(full_x, full_y)

# --- MODEL ---

def getDatedDirs(dir):
    for dir_path in Path(dir).iterdir():
        if dir_path.is_dir():
            dir_date = pd.to_datetime(dir_path.name, format="%Y%m%d", errors='coerce')
            if pd.notna(dir_date):
                yield dir_path
                
sorted_dated_dirs = sorted(getDatedDirs(DIRECTORY), reverse=True)

class PyPlotModel:
    def __init__(self):
        self._data_sources = {}
        self.data_dict = {'left': None, 'right': None}
        self.possible_y_plots = [
            "Position", 
            "ExpectedLaserShotNo", # this one has "ShotTime" as "Shot" in 2019
            "actualpressure[bar]", 
            "X", "Y", "Z", "U", "V", "W"
        ]
        self.current_dir_idx = 0
        self._checked_files = set()     # .txt files whose header was already read
        self._initializeDataSources()
        self.dropdown_items = sorted(self._data_sources.keys())

    def _initializeDataSources(self):
        # Today's date can exist before any shots -> take the list from the previous date
        for dated_dir in sorted_dated_dirs:
            self._scanDir(dated_dir)
            if self._data_sources:
                break

    def _scanDir(self, dated_dir):
        for file_path in dated_dir.glob("*/*.txt"):
            if file_path in self._checked_files:
                continue    # header already read once
            folder_name = file_path.parent.name
            file_name = file_path.stem
            today_path = sorted_dated_dirs[0] / folder_name / file_path.name

            try:
                df = pd.read_csv(file_path, sep='\t', comment='#', nrows=0)
            except (pd.errors.EmptyDataError, FileNotFoundError):
                continue  # File just created or being recreated -> picked up on a later refresh
            self._checked_files.add(file_path)
            
            for y_name in self.possible_y_plots:
                if y_name in df.columns:
                    item_name = f"{folder_name} - {file_name} - {y_name}"
                    self._data_sources[item_name] = {
                        # Always today's folder (refresh/live read this), even if the file doesn't exist yet
                        'path': today_path,
                        'y_name': y_name
                    }

    def refreshDataSources(self):
        """Rescans the newest folder for newly recorded devices. Returns True if the dropdown list changed."""
        n_before = len(self._data_sources)
        self._scanDir(sorted_dated_dirs[0])
        self.dropdown_items = sorted(self._data_sources.keys())
        return len(self._data_sources) > n_before

    def _fetchData(self, path, y_name):
        # X, Y and Z values are saved in .txt wrongly.
        y_col = {"X": "Z", "Y": "X", "Z": "Y"}.get(y_name, y_name)
        # only parse the time column and the one column we plot
        try:
            df = pd.read_csv(path, sep='\t', comment='#', usecols=lambda c: c in ('ShotTime', 'Shot', y_col))   # make usecols=callable 
        # instead of a list so we can put possible names not necessarily in csv (e.g. 'Shot')
        except (FileNotFoundError, pd.errors.EmptyDataError):
            return {'x_data': np.array([]), 'y_data': np.array([]), 'y_name': y_name}

        # Handle 2019 legacy files where 'ShotTime' was named 'Shot'
        time_col = 'ShotTime' if 'ShotTime' in df.columns else 'Shot'
        if time_col not in df.columns or y_col not in df.columns or pd.api.types.is_numeric_dtype(df[time_col]):
            # no usable timestamps (no time column, or only numbers like 20221122) -> treat like an empty file
            return {'x_data': np.array([]), 'y_data': np.array([]), 'y_name': y_name}
        x_data = pd.to_datetime(df[time_col].str.replace('_', ' ')).dt.tz_localize('Europe/Berlin').astype('int64').to_numpy() / 1e9
        y_data = df[y_col].to_numpy()
        valid_data_mask = np.isfinite(y_data) & (np.abs(y_data) < 1e12)
        x_data, y_data = x_data[valid_data_mask], y_data[valid_data_mask]
        return {
            'x_data': x_data,
            'y_data': y_data,
            'y_name': y_name
        }

    def getDirMidnightEpoch(self, idx):
        """Returns the Unix timestamp (seconds) of 00:00:00 Europe/Berlin for sorted_dated_dirs[idx]."""
        dir_name = sorted_dated_dirs[idx].name
        midnight_berlin = pd.to_datetime(dir_name, format="%Y%m%d").tz_localize("Europe/Berlin")
        return midnight_berlin.timestamp()

    def getFilePath(self, selected_item):
        "Used for QWatcher: watcher needs the file path as a string."
        return str(self._data_sources[selected_item]['path'])
    
    def loadData(self, side, selected_item):
        self.data_dict[side] = None # clears data upon new loading: necessary so that 
                                    # loadHistoryData knows whether to append or load new data based on this
        loading_idx = 0
        # Load up to current_dir_idx, and if the device wasn't recorded in current_dir_idx,
        # keep searching older directories until we find its first recorded file.
        # Fixes bug where file not recorded (or recorded empty) in one experiment date
        while loading_idx < len(sorted_dated_dirs):
            self.loadHistoryData(side, selected_item, loading_idx)
            if loading_idx >= self.current_dir_idx and self.data_dict[side] is not None:
                break
            loading_idx += 1
        self.current_dir_idx = max(self.current_dir_idx, min(loading_idx, len(sorted_dated_dirs) - 1))

    def loadHistoryData(self, side, selected_item, idx):
        original_path = self._data_sources[selected_item]['path']
        older_dir = sorted_dated_dirs[idx]    
        older_path = older_dir / original_path.parent.name / original_path.name

        if older_path.exists(): # makes sure path exists even if dir is not oldest (some days camera is not recorded)
            older_data = self._fetchData(
                older_path,
                self._data_sources[selected_item]['y_name']
            )
            older_x, older_y = older_data['x_data'], older_data['y_data']
            if len(older_x) == 0:
                return False  # Guard against empty .txt files with 0 rows

            if self.data_dict[side]:    # checks if there's data to know whether to go append or only load
                self.data_dict[side]['x_list'].insert(0, older_x)
                self.data_dict[side]['y_list'].insert(0, older_y)
                self.data_dict[side]['min_x'] = min(self.data_dict[side]['min_x'], older_x.min())
            else:
                self.data_dict[side] = {
                    'x_list': [older_x],
                    'y_list': [older_y],
                    'min_x': older_x.min(),
                    'y_name': older_data['y_name']
                }
            return True
        return False
            
    def refreshData(self, side, selected_item):
        new_data = self._fetchData(
            self._data_sources[selected_item]['path'],
            self._data_sources[selected_item]['y_name']
        )

        new_x, new_y = new_data['x_data'], new_data['y_data']
        if len(new_x) == 0:
            return
        if self.data_dict[side]:
            # checks if data dict is populated, otherwise refresh populates
            current_x_full = np.concatenate(self.data_dict[side]['x_list'])
            current_max_time = current_x_full.max()
            
            mask = new_x > current_max_time
            new_x, new_y = new_x[mask], new_y[mask]

            if len(new_x) > 0:
                self.data_dict[side]['x_list'].append(new_x)
                self.data_dict[side]['y_list'].append(new_y)
        else:
            self.data_dict[side] =  {
                'x_list': [new_x],
                'y_list': [new_y],
                'min_x': new_x.min(),
                'y_name': new_data['y_name']
            }

# --- CONTROLLER ---

class PyPlotController:
    def __init__(self, model, view):
        self._model = model
        self._view = view
        self._default_items = ['-- Select/Remove Left Data --', '-- Select/Remove Right Data --']
        self._load_history_connected = True
        self._view.setDropdownItems(self._model.dropdown_items)
        self._watcher = QFileSystemWatcher()
        self._retry_timer = QTimer(self._view)
        self._retry_timer.setSingleShot(True)
        self._retry_timer.setInterval(500)
        self._connectSignalsAndSlots()

    def _connectSignalsAndSlots(self):
        # changed textActivated to activated for compatability with pyqt5
        self._view.dropdown_left.activated.connect(lambda : self._execLoadNew('left'))
        self._view.dropdown_right.activated.connect(lambda : self._execLoadNew('right'))
        self._view.refresh_button.clicked.connect(self._execRefresh)
        self._view.print_button.clicked.connect(self._takeScreenshot)
        self._view.live_button.toggled.connect(self._toggleLive)
        self._watcher.fileChanged.connect(self._onFileChanged)
        self._view.plot_widget.sigXRangeChanged.connect(self._execLoadHistory)
        self._retry_timer.timeout.connect(lambda : self._onFileChanged(from_timer=True))

    def _toggleLive(self, live):
        self._view.live_button.setText("❚❚  Pause" if live else "▶  Play")
        self._view.refresh_button.setEnabled(not live)
        if not live:
            self._retry_timer.stop()
        self._updateWatchedFiles()  # should also run on pausing (outside if) bc it removes watched files
        if live:
            self._onFileChanged()

    def _plottedPaths(self):
        return {
            self._model.getFilePath(item)
            for item in map(self._view.getSelectedItem, self._view.sides)
            if item not in self._default_items
        }

    def _updateWatchedFiles(self):
        if self._watcher.files():
            self._watcher.removePaths(self._watcher.files())
        if self._view.live_button.isChecked():
            plotted = self._plottedPaths()
            existing = [p for p in plotted if Path(p).exists()] # You can be plotting older paths on startup
            # and press play while that path never existed on te newest date, so a path must be checked to exist for it to be watched.
            if existing:
                self._watcher.addPaths(existing)
            if plotted - set(self._watcher.files()):
                # If Play is active and we select a device that doesn't have a file in today's folder yet, 
                # _execLoadNew() calls _updateWatchedFiles(), which doesn't start _retry_timer — so Live won't 
                # watch that device when today's first shot arrives, and we must specify it manually.
                self._retry_timer.start()
            else:
                self._retry_timer.stop()
        else:
            self._retry_timer.stop()

    def _onFileChanged(self, path=None, from_timer=False):
        if not self._view.live_button.isChecked():  # possible late retry from QTimer is not wanted when unChecked
            return

        # If a watched file is deleted, renamed or replaced, Qt emits fileChanged one last time 
        # and then drops that path from its list. If a new file later appears under the same name, 
        # it isn't watched, and the plot silently stops updating. So, we need to add it manually
        # because deletion and creation is what happens during archiving.
        missing = self._plottedPaths() - set(self._watcher.files())
        readded = [p for p in missing if Path(p).exists()]
        if readded:
            failed = set(self._watcher.addPaths(readded))
            readded = [p for p in readded if p not in failed]
        if self._plottedPaths() - set(self._watcher.files()):
            self._retry_timer.start()
        else:
            self._retry_timer.stop()
        if from_timer and not readded:
            # skip refresh
            return

        try:
            self._execRefresh()
        except Exception as e:
            print(f"Live refresh failed: {e}")
    
    def _execLoadNew(self, side):
        self._updateWatchedFiles()
        selected_item = self._view.getSelectedItem(side)

        if selected_item in self._default_items:
            # checks if default item is chosen to clear plot
            self._model.data_dict[side] = None
            self._view.lines[side].setVisible(False)
            self._view.drawNewPlot(self._model.data_dict)
            return

        was_empty = not any(self._model.data_dict.values()) 
        if was_empty:
            # checks if both plots are empty to decide on autoRange, as well as data-loading, mechanisms
            self._model.current_dir_idx = 0
            self._view.view_boxes[side].enableAutoRange()
            # interestingly, if vb1 is loaded first, we only need the else clause. This comes from a quirk in pg: once
            # self.curves['left'].setData(...) in the view, vb1 autoranges bfr the else block here is called,
            # and since vb2's x-axis is linked to vb1's, it follows suit. On the contrary, if vb2 is loaded first,
            # vb1 doesn't autorange and neither does vb2, hence the if/else block.
        else:
            self._view.view_boxes[side].enableAutoRange('y')
        prev_idx = self._model.current_dir_idx
        self._model.loadData(side, selected_item)

        # backfill the other side for any dirs the new side skipped past in case new side had missing dates
        other = 'right' if side == 'left' else 'left'
        if self._model.data_dict[other]:
            other_item = self._view.getSelectedItem(other)
            for idx in range(prev_idx + 1, self._model.current_dir_idx + 1):
                self._model.loadHistoryData(other, other_item, idx)
        self._view.drawNewPlot(self._model.data_dict)

        if was_empty:   # Added to fix bug introduced by autDownSample in view
            self._view.fitX()

        is_at_end = self._model.current_dir_idx >= len(sorted_dated_dirs) - 1
        for s in self._view.sides:
            if self._model.data_dict[s]:
                self._isExhausted(is_at_end, s, self._model.data_dict[s]['min_x'])

    def _isExhausted(self, boolean, side, minimum):
        if boolean:
            self._view.lines[side].setValue(minimum)
            self._view.lines[side].setVisible(True)
            
            if self._load_history_connected:
                self._view.plot_widget.sigXRangeChanged.disconnect(self._execLoadHistory)
                self._load_history_connected = False
        else:
            self._view.lines[side].setVisible(False)
            if not self._load_history_connected:    # not really needed but leave it for future changes
                self._view.plot_widget.sigXRangeChanged.connect(self._execLoadHistory)
                self._load_history_connected = True
            
        return boolean
        
    def _execRefresh(self):
        if self._model.refreshDataSources():
            # Helpful if initial plotting happened in a later date than the newest
            self._view.setDropdownItems(self._model.dropdown_items)
        for side in ['left', 'right']:
            selected_item = self._view.getSelectedItem(side)
            
            if selected_item in self._default_items:
                continue

            self._model.refreshData(side, selected_item)

        self._view.updatePlot(self._model.data_dict)
        if self._view.follow_x:
            self._view.fitX()   # keep showing all data until the user pans/zooms

    def _execLoadHistory(self, emitter, x_range): 
        # Ignore X-range changes caused by the "A" button, autoRange(), setData(), or window resizing
        if not self._view.vb1._is_user_interacting:
            return

        if not any(self._model.data_dict.values()):
            # if both sides are None returns
            return

        # Compare x_min against the midnight of the oldest directory index checked so far
        current_dir_midnight = self._model.getDirMidnightEpoch(self._model.current_dir_idx)
        x_min, x_max = x_range
        if x_min < current_dir_midnight:
            any_data_loaded = False
            # Step backward through directories while view is left of directory midnight
            # OR until at least one plotted device finds a non-empty file across a multi-day gap; again, 
            # against bug where file not recorded for a day or more.
            while (
                self._model.current_dir_idx < len(sorted_dated_dirs) - 1
                and (x_min < self._model.getDirMidnightEpoch(self._model.current_dir_idx) or not any_data_loaded)
            ):
                self._model.current_dir_idx += 1
                for side in self._view.sides:
                    if self._model.data_dict[side]:
                        selected_item = self._view.getSelectedItem(side)
                        loaded = self._model.loadHistoryData(
                            side, selected_item, self._model.current_dir_idx
                        )
                        any_data_loaded = any_data_loaded or loaded

            if any_data_loaded:
                # Ensure X auto-range is off before setData() in updatePlot() so adding older points never re-triggers autoRange
                self._view.vb1.disableAutoRange(axis=pg.ViewBox.XAxis)
                self._view.updatePlot(self._model.data_dict)

            # Check if we have reached the final directory and show end-of-history lines
            is_at_end = self._model.current_dir_idx >= len(sorted_dated_dirs) - 1
            for side in self._view.sides:
                if self._model.data_dict[side]:
                    side_oldest_x = self._model.data_dict[side]['min_x']
                    self._isExhausted(is_at_end, side, side_oldest_x)

    def _takeScreenshot(self):
        current_date = sorted_dated_dirs[0].name
        gui_name = "history_gui" 

        try:
            save_dir = Path(DIRECTORY) / current_date / "gui_screenshots" / gui_name
            save_dir.mkdir(parents=True, exist_ok=True) 

            timestamp = pd.Timestamp.now().strftime("%Y%m%d_%H%M%S")
            filename = f"screenshot_{timestamp}.png"
            filepath = str(save_dir / filename)

            window_image = self._view.grab()

            clipboard = QApplication.clipboard()
            clipboard.setPixmap(window_image)
            window_image.save(filepath, "PNG")

            QMessageBox.information(
                self._view, 
                "Screenshot Saved", 
                f"Image copied to clipboard and saved to:\n.../{current_date}/.../{filename}"
            )
        except Exception as e:
            QMessageBox.warning(
                self._view,
                "Error",
                f"Could not save the screenshot!\nError: {e}"
            )
        
def main():
    pyplotApp = QApplication([])
    pyplotApp.setWindowIcon(QtGui.QIcon(PROD_IMAGE))
    pyplotWindow = PyPlotWindow()
    pyplotWindow.show()
    controller = PyPlotController(model=PyPlotModel(), view=pyplotWindow)   # saves to a variable for garbage collector
    sys.exit(pyplotApp.exec())
    
if __name__ == "__main__":
    main()
