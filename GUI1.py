import sys
from pathlib import Path
import pandas as pd
import pyqtgraph as pg
from functools import partial

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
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
        self._top_layout.addWidget(self.dropdown_right, 2)
        self._top_layout.addStretch(1)
        self._top_layout.addWidget(self.refresh_button, 1)

        self._generalLayout.addLayout(self._top_layout)
    
    def setDropdownItems(self, items):
        self.dropdown_left.addItems(items)
        self.dropdown_right.addItems(items)
    
    def getSelectedItem(self, side):
        return self.dropdown_left.currentText() if side == 'left' else self.dropdown_right.currentText()

    def _createPlotWidget(self):
        self.plot_widget = pg.PlotWidget(axisItems={'bottom': pg.DateAxisItem(orientation='bottom')}) # followup
        self.plot_widget.showGrid(x=True, y=True)
        self._generalLayout.addWidget(self.plot_widget)

        self._legend = self.plot_widget.addLegend()
        # adds vertical lines to highlight end of displayed history data
        left_pen = pg.mkPen({'color': 'y', 'width': 1, 'style': Qt.PenStyle.DashLine})
        right_pen = pg.mkPen({'color' : 'r', 'width' : 1, 'style': Qt.PenStyle.DotLine})
        self.left_line = pg.InfiniteLine(pen=left_pen)
        self.left_line.setVisible(False)
        self.right_line = pg.InfiniteLine(pen=right_pen)
        self.right_line.setVisible(False)

        self.p1 = self.plot_widget.plotItem
        # Make a None check on vb and plotItem
        self.vb1 = self.p1.vb
        self.p1.showAxis('right')
        self.p1.setLabel('bottom', 'ShotTime')
        self.p1.addItem(self.left_line)
        self.p1.addItem(self.right_line)
        self.vb2 = pg.ViewBox()
        self.p1.scene().addItem(self.vb2)
        self.p1.getAxis('right').linkToView(self.vb2)
        self.vb2.setXLink(self.vb1)
        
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
            if data_dict[side]: # makes sure the data isn't None.
                self._setPlotData(side, data_dict)
                self.p1.setLabel(side, data_dict[side]['y_data']['name'])
                self._legend.addItem(self.curves[side], name=data_dict[side]['y_data']['name'])

    def updatePlot(self, data_dict):
        for side in self.sides:
            if data_dict[side]: 
                self._setPlotData(side, data_dict)

    def _setPlotData(self, side, data_dict):
        self.curves[side].setData(data_dict[side]['x_data'].to_numpy(), data_dict[side]['y_data']['data'].to_numpy())
        #.to_numpy() for efficiency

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
            "ExpectedLaserShotNo", 
            "actualpressure[bar]", 
            "X", "Y", "Z", "U", "V", "W"
        ]
        self.current_dir_idx = {'left': 0, 'right': 0}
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

    def _fetchData(self, path, y_name): # how to handle the raise here without ruining the rest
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
        self.current_dir_idx[side] = 0
        self.data_dict[side] = self._fetchData(
            self._data_sources[selected_item]['path'],
            self._data_sources[selected_item]['y_name']
        )

    def loadHistoryData(self, side, selected_item):
        original_path = self._data_sources[selected_item]['path']

        self.current_dir_idx[side] += 1
        # Stops when oldest dir is reached
        if self.current_dir_idx[side] >= len(sorted_dated_dirs):
            return True

        older_dir = sorted_dated_dirs[self.current_dir_idx[side]]
        older_path = older_dir / original_path.parent.name / original_path.name

        if older_path.exists(): # Makes sure path exists even if dir is not oldest (some days camera is not recorded)
            older_data = self._fetchData(
                older_path,
                self._data_sources[selected_item]['y_name']
            )
            # Make a None check on data_dict[side]
            older_x, older_y = older_data['x_data'], older_data['y_data']['data']
            current_x, current_y = self.data_dict[side]['x_data'], self.data_dict[side]['y_data']['data']

            self.data_dict[side]['x_data'] = pd.concat([older_x, current_x], ignore_index=True)
            self.data_dict[side]['y_data']['data'] = pd.concat([older_y, current_y], ignore_index=True)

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

        self._loadHistoryConnected = {'left' : True, 'right' : True}
        self._left_slot = partial(self._loadHistoryPLot, side='left')
        self._right_slot = partial(self._loadHistoryPLot, side='right')
        self._view.setDropdownItems(self._model.dropdown_items)
        self._connectSignalsAndSlots()
    
    def _loadPlot(self, side):
        selected_item = self._view.getSelectedItem(side)
        self._model.loadData(side, selected_item)
        self._view.drawNewPlot(self._model.data_dict)

        # check which type of autoRange is desired and explain the loading caveat
        self._view.view_boxes[side].enableAutoRange()
        self._view.lines[side].setVisible(False)

        if not self._loadHistoryConnected[side]:
            slot_map = {
                'left': self._left_slot,
                'right': self._right_slot
            }
            self._view.plot_widget.sigXRangeChanged.connect(slot_map[side])
            self._loadHistoryConnected[side] = True
        
    def _refreshPlot(self):
        for side in ['left', 'right']:
            selected_item = self._view.getSelectedItem(side)
            self._model.refreshData(side, selected_item)

        self._view.drawNewPlot(self._model.data_dict)
        print("Refreshsed")
    
    def _loadHistoryPLot(self, emitter, x_range, side): # sigXRangeChanged signal object passes the emitter
        # object as a first arg to the list of connected funcs and the x_range as second
        x_min, x_max = x_range

        if self._model.data_dict[side] == None: # Checks if data is loaded
            return
        
        oldest_x = self._model.data_dict[side]['x_data'].min()
        midnight_min = pd.to_datetime(oldest_x, unit='s').normalize()
        # make the mask on the prev day's date later
        x_min_dt = pd.to_datetime(x_min, unit='s')

        if x_min_dt < midnight_min:
            selected_item = self._view.getSelectedItem(side)

            # Loads historyData and checks if data is exhausted
            is_exhausted = self._model.loadHistoryData(side, selected_item)
            if is_exhausted:
                self._view.lines[side].setValue(oldest_x)
                self._view.lines[side].setVisible(True)
                disconnect_slot = self._left_slot if side == 'left' else self._right_slot
                self._view.plot_widget.sigXRangeChanged.disconnect(disconnect_slot)
                self._loadHistoryConnected[side] = False

            self._view.updatePlot(self._model.data_dict)

    def _connectSignalsAndSlots(self):
        # changed textActivated to activated for compatability with pyqt5
        self._view.dropdown_left.activated.connect(lambda : self._loadPlot('left'))
        self._view.dropdown_right.activated.connect(lambda : self._loadPlot('right'))
        self._view.refresh_button.clicked.connect(self._refreshPlot)
        self._view.plot_widget.sigXRangeChanged.connect(self._left_slot)
        self._view.plot_widget.sigXRangeChanged.connect(self._right_slot)
        
def main():
    pyplotApp = QApplication([])
    pyplotWindow = PyPlotWindow()
    pyplotWindow.show()
    controller = PyPlotController(model=PyPlotModel(), view=pyplotWindow)   # saves to a variable for garbage collector
    sys.exit(pyplotApp.exec())
    

if __name__ == "__main__":
    main()
