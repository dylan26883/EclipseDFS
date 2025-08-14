import sys
import asyncio
from PyQt5.QtWidgets import QApplication, QWidget, QPushButton, QVBoxLayout, QListWidget, QFileDialog, QLabel
from PyQt5.QtCore import pyqtSlot, QTimer
from PyQt5.QtWidgets import QTableWidget, QTableWidgetItem, QHeaderView, QScrollArea
from PyQt5.QtGui import QPixmap
import requests
import os

class FileStorageApp(QWidget):
    def __init__(self, app_manager):
        super().__init__()
        self.central_server_urls = [
            os.getenv('CENTRAL_SERVER1_URL'),
            os.getenv('CENTRAL_SERVER2_URL'),
            os.getenv('CENTRAL_SERVER3_URL')
        ]
        self.app_manager = app_manager
        self.initUI()

    def initUI(self):
        '''initUI()
        Builds the UI window
        '''
        self.setWindowTitle('EclipseDFS P2P Storage')
        self.setGeometry(100, 100, 600, 400)

        layout = QVBoxLayout()

        # Label for displaying the port number
        portLabel = QLabel(f'Port: {self.app_manager.port}')
        layout.addWidget(portLabel)

        # Initialize the table for nodes (if needed) and files
        nodesLabel = QLabel('Discoverable Nodes')
        layout.addWidget(nodesLabel)  # Add the label to the layout
        self.nodesList = QListWidget() 
        layout.addWidget(self.nodesList)
        self.updateNodesList()

        self.filesTable = QTableWidget()
        self.filesTable.setColumnCount(2)  # Two columns: Filename and Hash
        self.filesTable.setHorizontalHeaderLabels(["Filename", "Hash"])
        self.filesTable.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.filesTable)

        self.uploadButton = QPushButton('Upload File')
        self.uploadButton.clicked.connect(self.uploadFile)
        layout.addWidget(self.uploadButton)

        # Add a refresh button or timer for updating file list  
        self.refreshButton = QPushButton('Refresh Files List')
        self.refreshButton.clicked.connect(self.updateFilesList)
        layout.addWidget(self.refreshButton)

        # Add a refresh timer for updating the files list automatically
        self.refreshTimer = QTimer(self) 
        self.refreshTimer.setInterval(10000)  
        self.refreshTimer.timeout.connect(self.updateFilesList)  
        self.refreshTimer.timeout.connect(self.updateNodesList)  
        self.refreshTimer.start() 

        # Retrieve file button
        self.retrieveButton = QPushButton('Retrieve File')
        self.retrieveButton.clicked.connect(self.retrieveFile)
        layout.addWidget(self.retrieveButton)

        self.setLayout(layout)


    def updateNodesList(self):
        ''' updateNodesList()
        Updates the discoverable nodes list from the central server
        '''
        self.nodesList.clear()  # Clear the current list

        # Successfully fetched flag
        successfully_fetched = False

        for server in self.central_server_urls:
            if successfully_fetched:
                # If successfully fetched from one server, no need to try the others
                break

            try:
                # Attempt to connect to the server
                response = requests.get(f"{server}/peers", timeout=5) 
                if response.status_code == 200:
                    # If successful, parse peers and update the list
                    peers = response.json()
                    for peer in peers:
                        self.nodesList.addItem(peer)
                    successfully_fetched = True  # Mark as successfully fetched
                    print(f"Successfully fetched peers from {server}")
                else:
                    # If response code is not 200, print the failure status
                    print(f"Failed to fetch peers from {server}: {response.status_code}")
            except requests.exceptions.RequestException as e:
                # Catch any request exceptions, including connection errors and timeouts
                print(f"Error requesting peers from central server {server}: {e}")

        if not successfully_fetched:
            # If unable to fetch from any server, notify the user
            print("Failed to fetch peers from any central server.")


    def updateFilesList(self):
        ''' updateFilesList()
        Updates the list of files found in the network.
        '''
        self.filesTable.clearContents()
        self.filesTable.setRowCount(0)  # Reset the table

        try:
            with open('files.iftp', 'r') as file:
                lines = file.readlines()
                for line in lines:
                    filename, filehash = line.strip().split(',')
                    rowPosition = self.filesTable.rowCount()
                    self.filesTable.insertRow(rowPosition)
                    self.filesTable.setItem(rowPosition, 0, QTableWidgetItem(filename))
                    self.filesTable.setItem(rowPosition, 1, QTableWidgetItem(filehash))

        except FileNotFoundError:
            print("File list not found.")

    @pyqtSlot()
    def uploadFile(self):
        '''uploadFile()
        Uploads a file to the network.
        '''
        if not self.app_manager.dht_node.server.protocol:
            print("Server not ready. Please wait.")
            return
        fname = QFileDialog.getOpenFileName(self, 'Open file', '/home')
        if fname[0]:
            print("Uploading file:", fname[0])
            asyncio.run(self.app_manager.get_splitter().file_split(fname[0]))

    @pyqtSlot()
    def retrieveFile(self):
        '''retrieveFile()
        Retrieve file from the network
        '''
        selectedItems = self.filesTable.selectedItems()
        if not selectedItems:
            print("No file selected.")
            return
        
        # Filename is in the first column
        filename = selectedItems[0].text()
        
        # Reassemble file
        try:
            self.app_manager.get_splitter().file_join(filename)
            self.displayFileContent(filename)
        except Exception as e:
            print(f"Failed to retrieve file: {e}")


    def displayFileContent(self, filename):
        '''displayFileContent()
        Displays the retrieved file based on its type.
        '''
        # Determine the file extension
        _, file_extension = os.path.splitext(filename)

        # Create a new window to display the file content
        self.fileDisplayWindow = QWidget()
        self.fileDisplayWindow.setWindowTitle(filename)
        layout = QVBoxLayout()
        self.fileDisplayWindow.setLayout(layout)
        self.fileDisplayWindow.setGeometry(200, 200, 600, 400)

        # Check if the file is an image
        if file_extension.lower() in ['.png', '.jpg', '.jpeg', '.bmp', '.gif']:
            try:
                pixmap = QPixmap(filename)
                label = QLabel()
                label.setPixmap(pixmap)
                label.setScaledContents(True)
                
                # Create a scroll area for image larger than the window
                scrollArea = QScrollArea()
                scrollArea.setWidget(label)
                scrollArea.setWidgetResizable(True)
                layout.addWidget(scrollArea)
            except Exception as e:
                print(f"Error displaying the image: {e}")
        
        # Text file
        else: 
            try:
                with open(filename, 'r') as file:
                    content = file.read()

                contentLabel = QLabel(content)
                contentLabel.setWordWrap(True)

                # Enable scrolling for long texts
                scrollArea = QScrollArea()
                scrollArea.setWidget(contentLabel)
                scrollArea.setWidgetResizable(True)
                layout.addWidget(scrollArea)
            except Exception as e:
                print(f"Error displaying the text file: {e}")

        self.fileDisplayWindow.show()
