import sys
from pathlib import Path
import pandas as pd
import pyqtgraph as pg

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
        self.top_layout = QHBoxLayout()
        self.refresh_button = QPushButton("Refresh")
        self.dropdown = QComboBox()
        self.top_layout.addWidget(self.dropdown)
        self.top_layout.addStretch()
        self.top_layout.addWidget(self.refresh_button)
        self._generalLayout.addLayout(self.top_layout)
    
    def setDropdownItems(self, items):
        self.dropdown.addItems(items)
    
    def getSelectedItem(self):
        return self.dropdown.currentText()

    def _createPlotWidget(self):
        self.plot_widget = pg.PlotWidget(axisItems={'bottom': pg.DateAxisItem(orientation='bottom')}) # followup
        self.plot_widget.showGrid(x=True, y=True)
        self._generalLayout.addWidget(self.plot_widget)
    
    def drawPlot(self, data_dict):
        self.plot_widget.clear()
        self.plot_widget.setLabel('left', data_dict['y_data']['name']) 
        self.plot_widget.setLabel('bottom', 'ShotTime')
        self.plot_widget.plot(data_dict['x_data'], data_dict['y_data']['data'], pen=None, symbol='o', symbolSize=5, symbolPen='y', symbolBrush='y', name=data_dict['y_data']['name'])

# ---------------- MODEL-------------

def getDatedDirs(dir):
    for dir_path in Path(dir).iterdir():
        if dir_path.is_dir():
            dir_date = pd.to_datetime(dir_path.name, format="%Y%m%d", errors='coerce')
            if pd.notna(dir_date):
                yield dir_path
                
sorted_dated_dirs = sorted(getDatedDirs(DIRECTORY), reverse=True)

# The above runs only once in the program's time to lower runtime, but it would be a problem for refresh 
# if the experiment is being run during midnight. So, maybe see if it's a necessary problem to modify this
# to run everytime a refresh is activated.

class PyPlotModel:
    def __init__(self):
        self._data_sources = {}
        self.data_dict = {}
        self.possible_y_plots = [
            "Position", 
            "ExpectedLaserShotNo", 
            "actualpressure[bar]", 
            "X", "Y", "Z", "U", "V", "W"
        ]
        self.current_dir_idx = 0
        self._initializeDataSources()
        self.dropdown_items = sorted(self._data_sources.keys())

    def _initializeDataSources(self): 
        for file_path in sorted_dated_dirs[self.current_dir_idx].rglob("*.txt"):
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
    
    def loadData(self, selected_item):
        self.current_dir_idx = 0
        self.data_dict = self._fetchData(
            self._data_sources[selected_item]['path'],
            self._data_sources[selected_item]['y_name']
        )

    def loadHistoryData(self, selected_item):
        original_path = self._data_sources[selected_item]['path']

        self.current_dir_idx += 1
        if self.current_dir_idx >= len(sorted_dated_dirs):
            return 1

        older_dir = sorted_dated_dirs[self.current_dir_idx]
        older_path = older_dir / original_path.parent.name / original_path.name

        if older_path.exists():
            older_data = self._fetchData(
                older_path,
                self._data_sources[selected_item]['y_name']
            )

            older_x, older_y = older_data['x_data'], older_data['y_data']['data']
            current_x, current_y = self.data_dict['x_data'], self.data_dict['y_data']['data']

            self.data_dict['x_data'] = pd.concat([older_x, current_x], ignore_index=True)
            self.data_dict['y_data']['data'] = pd.concat([older_y, current_y], ignore_index=True)
    #test comment.
    def refreshData(self, selected_item):
        new_data = self._fetchData(
            self._data_sources[selected_item]['path'],
            self._data_sources[selected_item]['y_name']
        )
        
        if self.data_dict:
            new_x, new_y = new_data['x_data'], new_data['y_data']['data']
            current_x, current_y = self.data_dict['x_data'], self.data_dict['y_data']['data']

            current_max_time = current_x.max()
            mask = new_x > current_max_time
            
            new_x, new_y = new_x[mask], new_y[mask]

            self.data_dict['x_data'] = pd.concat([current_x, new_x], ignore_index=True)
            self.data_dict['y_data']['data'] = pd.concat([current_y, new_y], ignore_index=True)
        else:
            self.data_dict = new_data

        print("Refreshed")

# --------------Controller------------

class PyPlotController:
    def __init__(self, model, view):
        self._model = model
        self._view = view

        self._loadHistoryConnected = True
        self._view.setDropdownItems(self._model.dropdown_items)
        self._connectSignalsAndSlots()
    
    def _loadPlot(self, selected_item):
        self._model.loadData(selected_item)
        self._view.drawPlot(self._model.data_dict)

        self._view.plot_widget.enableAutoRange()

        if not self._loadHistoryConnected:
            self._view.plot_widget.sigXRangeChanged.connect(self._loadHistoryPlot)
            self._loadHistoryConnected = True
        
    def _refreshPlot(self):
        selected_item = self._view.getSelectedItem()
        self._model.refreshData(selected_item)
        self._view.drawPlot(self._model.data_dict)
    
    def _loadHistoryPlot(self, emitter, x_range):
        x_min, x_max = x_range
        midnight_min = pd.to_datetime(self._model.data_dict['x_data'].min(), unit='s').normalize()
        x_min_dt = pd.to_datetime(x_min, unit='s')

        if x_min_dt < midnight_min:
            selected_item = self._view.getSelectedItem()
            if self._model.loadHistoryData(selected_item) == 1:
                self._view.plot_widget.sigXRangeChanged.disconnect(self._loadHistoryPlot)
                self._loadHistoryConnected = False
                print('No more historical data')
            self._model.loadHistoryData(selected_item)
            self._view.drawPlot(self._model.data_dict)

    def _connectSignalsAndSlots(self):
        self._view.dropdown.textActivated.connect(self._loadPlot)
        self._view.refresh_button.clicked.connect(self._refreshPlot)
        self._view.plot_widget.sigXRangeChanged.connect(self._loadHistoryPlot)
        
def main():
    pyplotApp = QApplication([])
    pyplotWindow = PyPlotWindow()
    pyplotWindow.show()
    controller = PyPlotController(model=PyPlotModel(), view=pyplotWindow)
    sys.exit(pyplotApp.exec())
    

if __name__ == "__main__":
    main()
