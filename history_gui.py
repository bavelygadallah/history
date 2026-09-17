from decimal import DivisionByZero
import sys
from pathlib import Path
import pandas as pd
import pyqtgraph as pg

from pyqtgraph.Qt.QtCore import Qt
from pyqtgraph.Qt.QtWidgets import (
    QApplication,
    QMainWindow,
    QPushButton,
    QHBoxLayout,
    QVBoxLayout,
    QComboBox,
    QWidget,
)

WINDOW_SIZE_X = 1000
WINDOW_SIZE_Y = 600
# DIRECTORY = r"Y:\project\agkarsch\Electrons_Cala"
DIRECTORY = r"D:\My Drive\DAAD\hiwi\history_gui"

class PyPlotWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PyPlot")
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
        self.dropdown_left = QComboBox()
        self.dropdown_right = QComboBox()

        self._top_layout.addWidget(self.dropdown_left, 2)
        self._top_layout.addStretch(1)
        self._top_layout.addWidget(self.refresh_button, 1)
        self._top_layout.addStretch(1)
        self._top_layout.addWidget(self.dropdown_right, 2)

        self._generalLayout.addLayout(self._top_layout)
    
    def setDropdownItems(self, items):
        self.dropdown_left.addItems(["-- Select Left Data --"] + items)
        self.dropdown_right.addItems(["-- Select Right Data --"] + items)
    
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
        
        self._updateResize()
        self.vb1.sigResized.connect(self._updateResize)

        # used PlotDataItem instead of plot() for efficient plotting with setData()
        self.curve1 = pg.PlotDataItem(pen=None, symbol='o', symbolPen='y', symbolSize=5, symbolBrush='y')
        self.curve2 = pg.PlotDataItem(pen=None, symbol='o', symbolPen='r', symbolSize=5, symbolBrush='r')
        self.p1.addItem(self.curve1)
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

    def _updateResize(self): # aligns vb2 to vb1's borders upon instantiation and resizing
        self.vb2.setGeometry(self.vb1.sceneBoundingRect())
        self.vb2.linkedViewChanged(self.vb1, self.vb2.XAxis)    # usual practice in pg for sync.
    
    def drawNewPlot(self, data_dict):
        self._legend.clear()

        for side in self.sides:
            if data_dict[side]: # makes sure the data isn't None, wipes the screen
                self._setPlotData(side, data_dict)
                self.p1.setLabel(side, data_dict[side]['y_data']['name'])   # type: ignore
                self._legend.addItem(self.curves[side], name=data_dict[side]['y_data']['name'])
            else:
                self.curves[side].clear()
                self.p1.setLabel(side, '')  #type: ignore
                # the reason it wipes the screen explicitly is to make selecting 'default' item clear the screen

    def updatePlot(self, data_dict):
        for side in self.sides:
            if data_dict[side]: 
                self._setPlotData(side, data_dict)

    def _setPlotData(self, side, data_dict):
        self.curves[side].setData(data_dict[side]['x_data'].to_numpy(), data_dict[side]['y_data']['data'].to_numpy())
        #.to_numpy() for efficiency

class YSyncedViewBox(pg.ViewBox):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._is_canvas = False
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
        super().mouseDragEvent(event, axis)
        self._is_canvas = False
    
    def wheelEvent(self, event, axis=None):
        self._is_canvas = (axis is None)
        super().wheelEvent(event, axis)
        self._is_canvas = False

# ---------------- MODEL-------------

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
        self._initializeDataSources()
        self.dropdown_items = sorted(self._data_sources.keys())

    def _initializeDataSources(self): 
        for file_path in sorted_dated_dirs[0].rglob("*.txt"):
            folder_name = file_path.parent.name
            file_name = file_path.stem

            df = pd.read_csv(file_path, sep='\t', comment='#')

            for y_name in self.possible_y_plots:
                if y_name in df.columns:
                    item_name = f"{folder_name} - {file_name} - {y_name}"
                    self._data_sources[item_name] = {
                        'path': file_path,
                        'y_name': y_name
                    }

    def _fetchData(self, path, y_name):
        df = pd.read_csv(path, sep='\t', comment='#')
        # X, Y and Z values are saved in .txt wrongly.
        if y_name in ["X", "Y", "Z"]:
            swapped_name = {
                "X": "Z",
                "Y": "X",
                "Z": "Y"
            }[y_name]
            
            return {
                'x_data': pd.to_datetime(df['ShotTime']).dt.tz_localize('Europe/Berlin').astype('int64') / 1e9,
                'y_data': {'name': y_name, 'data': df[swapped_name]}
            }
        else:
            return {
                'x_data': pd.to_datetime(df['ShotTime']).dt.tz_localize('Europe/Berlin').astype('int64') / 1e9,
                'y_data': {'name': y_name, 'data': df[y_name]}
            }
    
    def loadData(self, side, selected_item):
        self.data_dict[side] = None # clears data upon new loading: necessary so that 
        # loadHistoryData knows whether to append or load new data based on this

        loading_idx = 0
        while loading_idx <= self.current_dir_idx:
            self.loadHistoryData(side, selected_item, loading_idx)
            loading_idx += 1

    def loadHistoryData(self, side, selected_item, idx):
        original_path = self._data_sources[selected_item]['path']
        older_dir = sorted_dated_dirs[idx]    
        older_path = older_dir / original_path.parent.name / original_path.name

        if older_path.exists(): # makes sure path exists even if dir is not oldest (some days camera is not recorded)
            older_data = self._fetchData(
                older_path,
                self._data_sources[selected_item]['y_name']
            )

            if self.data_dict[side]: # checks if there's data to know whether to go append or only load
                older_x, older_y = older_data['x_data'], older_data['y_data']['data']
                current_x, current_y = self.data_dict[side]['x_data'], self.data_dict[side]['y_data']['data']

                self.data_dict[side]['x_data'] = pd.concat([older_x, current_x], ignore_index=True)
                self.data_dict[side]['y_data']['data'] = pd.concat([older_y, current_y], ignore_index=True)
            else:
                self.data_dict[side] = older_data
            

    def refreshData(self, side, selected_item):
        new_data = self._fetchData(
            self._data_sources[selected_item]['path'],
            self._data_sources[selected_item]['y_name']
        )
        
        if self.data_dict[side]:  # checks if data dict is populated, otherwise refresh populates
            new_x, new_y = new_data['x_data'], new_data['y_data']['data']
            current_x, current_y = self.data_dict[side]['x_data'], self.data_dict[side]['y_data']['data']

            current_max_time = current_x.max()
            mask = new_x > current_max_time
            
            new_x, new_y = new_x[mask], new_y[mask]

            self.data_dict[side]['x_data'] = pd.concat([current_x, new_x], ignore_index=True)  
            self.data_dict[side]['y_data']['data'] = pd.concat([current_y, new_y], ignore_index=True)
        else:
            self.data_dict[side] = new_data

# --------------Controller------------

class PyPlotController:
    def __init__(self, model, view):
        self._model = model
        self._view = view

        # selecting default item erases data
        self._default_items = ['-- Select Left Data --', '-- Select Right Data --']

        self._load_history_connected = True
        self._view.setDropdownItems(self._model.dropdown_items)
        self._connectSignalsAndSlots()

    def _connectSignalsAndSlots(self):
        # changed textActivated to activated for compatability with pyqt5
        self._view.dropdown_left.activated.connect(lambda : self._loadPlot('left'))
        self._view.dropdown_right.activated.connect(lambda : self._loadPlot('right'))
        self._view.refresh_button.clicked.connect(self._refreshPlot)
        self._view.plot_widget.sigXRangeChanged.connect(self._loadHistoryPlot)
    
    def _loadPlot(self, side):
        selected_item = self._view.getSelectedItem(side)

        # checks if default item is chosen to clear plot
        if selected_item in self._default_items:
            self._model.data_dict[side] = None
            self._view.lines[side].setVisible(False)

            if not any(self._model.data_dict.values()): # sets index to 0 if both plots are empty
                self._model.current_dir_idx = 0

            self._view.drawNewPlot(self._model.data_dict)
            return

        # checks if both plots are empty to decide on autoRange mechanism
        if not any(self._model.data_dict.values()):
            self._view.view_boxes[side].enableAutoRange()
        # interestingly, if vb1 is loaded first, we only need the else clause. This comes from a quirk in pg: once
        # self.curves['left'].setData(...) in the view, vb1 autoranges bfr the else block here is called,
        # and since vb2's x-axis is linked to vb1's, it follows suit. On the contrary, if vb2 is loaded first,
        # vb1 doesn't autorange and neither does vb2, hence the if/else block.
        else:
            self._view.view_boxes[side].enableAutoRange('y')

        self._model.loadData(side, selected_item)
        self._view.drawNewPlot(self._model.data_dict)

        side_oldest_x = self._model.data_dict[side]['x_data'].min()
        # checks if data is exhausted to show vertical line and disconnect _loadHistoryPlot
        self._isExhausted(self._model.current_dir_idx >= len(sorted_dated_dirs) - 1, side, side_oldest_x)

    def _isExhausted(self, boolean, side, minimum):
        if boolean:
            self._view.lines[side].setValue(minimum)
            self._view.lines[side].setVisible(True)
            
            if self._load_history_connected:
                self._view.plot_widget.sigXRangeChanged.disconnect(self._loadHistoryPlot)
                self._load_history_connected = False
        else:
            self._view.lines[side].setVisible(False)
            if not self._load_history_connected:    # not really needed but leave it for future changes
                self._view.plot_widget.sigXRangeChanged.connect(self._loadHistoryPlot)
                self._load_history_connected = True
            
        return boolean
        
    def _refreshPlot(self):
        for side in ['left', 'right']:
            selected_item = self._view.getSelectedItem(side)
            
            if selected_item in self._default_items:
                continue

            self._model.refreshData(side, selected_item)

        self._view.drawNewPlot(self._model.data_dict)
        print("Refreshsed")
    
    def _loadHistoryPlot(self, emitter, x_range): # sigXRangeChanged signal object passes the emitter
        # object as a first arg to the list of connected funcs and the x_range as second
        x_min, x_max = x_range

        if not any(self._model.data_dict.values()): # if both sides are None returns
            return

        # calculates oldest x value in data_dict and compares to x_min to know whether to load history data or not
        mins = []
        for side in self._view.sides:
            if self._model.data_dict[side]:
                mins.append(self._model.data_dict[side]['x_data'].min())
        
        oldest_x = min(mins)
        midnight_min = pd.to_datetime(oldest_x, unit='s').normalize()

        # make the mask on the prev day's date later
        x_min_dt = pd.to_datetime(x_min, unit='s')

        if x_min_dt < midnight_min:
            # does is_exhausted on each side and returns if both are true. While both sides
            # share the same index, is_exhausted should be called twice to draw both lines
            is_finished = []
            for side in self._view.sides:
                if self._model.data_dict[side]:
                    side_oldest_x = self._model.data_dict[side]['x_data'].min()
                    is_finished.append(self._isExhausted(
                        self._model.current_dir_idx >= len(sorted_dated_dirs) - 1, 
                        side, side_oldest_x
                    ))

            if all(is_finished):
                return

            # if not all are exhausted, increments the index and calls loadHistoryData on each side

            self._model.current_dir_idx += 1

            for side in self._view.sides:
                if self._model.data_dict[side]:
                    selected_item = self._view.getSelectedItem(side)
                    self._model.loadHistoryData(side, selected_item, self._model.current_dir_idx)

        self._view.updatePlot(self._model.data_dict)
        
def main():
    pyplotApp = QApplication([])
    pyplotWindow = PyPlotWindow()
    pyplotWindow.show()
    controller = PyPlotController(model=PyPlotModel(), view=pyplotWindow)   # saves to a variable for garbage collector
    sys.exit(pyplotApp.exec())
    
if __name__ == "__main__":
    main()
