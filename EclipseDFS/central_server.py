import os
import sys
import grpc
import replication_pb2
import replication_pb2_grpc
import heartbeat_service_pb2
import heartbeat_service_pb2_grpc
import time
import threading
import json
import dotenv
from concurrent import futures
from google.protobuf.empty_pb2 import Empty
from flask import Flask, request, jsonify

# load .env file
dotenv.load_dotenv()

app = Flask(__name__)

# In-memory storage for active nodes
active_nodes = set()

class SequenceService(replication_pb2_grpc.SequenceServicer):

    # request: source, node
    def OptIn(self, request, context):
        
        print(f"Request received from {request.source}.")
        # Store the opted in ip
        active_nodes.add(request.node)
        print(f'Added {request.node} as requested by {request.source}')
    
        # Send back an ack
        return replication_pb2.WriteResponse(ack=str(1))
    

    # request: source, node
    def OptOut(self, request, context):
        print(f"Request received from {request.source}.")
        
        # Open channel with the backup
        with grpc.insecure_channel(f'localhost:{BACKUP_SERVERS_GRPC}') as channel:
            # Discord the opted out ip
            active_nodes.discard(request.node)
            print(f'Removed {request.node} as requested by {request.source}')
        
        # Send back an ack
        return replication_pb2.WriteResponse(ack=str(1))
    

class ViewService(heartbeat_service_pb2_grpc.ViewServiceServicer):
    def Heartbeat(self, request, context):

        peers = json.loads(request.active_nodes)
        
        # Refresh the set of active nodes
        active_nodes.clear()
        for peer in peers:
            active_nodes.add(peer)

        print(f"Got heartbeat from {request.source}")
        return Empty()


def start_heartbeat():
    while True:
        time.sleep(5)
        print(f"Currently active nodes: {active_nodes}")

        for backup_port in BACKUP_SERVERS_GRPC:
            try:
                # Open channel with the heartbeat server
                with grpc.insecure_channel(f'localhost:{backup_port}') as channel:
                    # Send a heartbeat
                    stub = heartbeat_service_pb2_grpc.ViewServiceStub(channel)
                    response = stub.Heartbeat(heartbeat_service_pb2.HeartbeatRequest(source=GRPC_PORT, active_nodes=json.dumps(list(active_nodes))))
                        
            except grpc.RpcError:
                print(f"No heartbeat received from localhost:{backup_port} after 5 seconds, might be down.")


@app.route('/peers', methods=['GET'])
def get_peers():
    """Endpoint for new users to discover existing peers."""
    return jsonify(list(active_nodes))


@app.route('/opt-in', methods=['POST'])
def opt_in():
    """Endpoint for nodes to opt in as potential peers."""
    node_address = request.json.get('address')
    if node_address:

        active_nodes.add(node_address)

        # Open channel with the backup
        with grpc.insecure_channel(f'localhost:{BACKUP_SERVERS_GRPC}') as channel:
            # Pass on request
            stub = replication_pb2_grpc.SequenceStub(channel)
            response = stub.OptIn(replication_pb2.WriteRequest(source=GRPC_PORT, node=node_address))

        return jsonify({'message': f'Node {node_address} opted in successfully'})
    
    else:
        return jsonify({'error': 'Missing node address'})


@app.route('/opt-out', methods=['POST'])
def opt_out():
    """Endpoint for nodes to opt out as potential peers."""
    node_address = request.json.get('address')
    if node_address:
        
        active_nodes.discard(node_address)

        # Open channel with the backup
        with grpc.insecure_channel(f'localhost:{BACKUP_SERVERS_GRPC}') as channel:
            # Pass on request
            stub = replication_pb2_grpc.SequenceStub(channel)
            response = stub.OptOut(replication_pb2.WriteRequest(source=GRPC_PORT, node=node_address))

        return jsonify({'message': f'Node {node_address} opted in successfully'})
    
    else:
        return jsonify({'error': 'Missing node address'})


if __name__ == '__main__':

    if len(sys.argv) != 2 and len(sys.argv) != 3:
        print("To run: python3 central_server.py <server num (1-3)>")
        sys.exit(1)

    SERVER_NUM = int(sys.argv[1])
    GRPC_PORT = os.getenv(f'GRPC_PORT{SERVER_NUM}')          # The port gRPC will be listening to
    BACKUP_SERVERS_GRPC = ('', '')                           # The port of the backup servers
    current_primary = os.getenv('CENTRAL_SERVER1_URL')       # Will keep track of the current primary
    
    # Identifying backups
    if SERVER_NUM == 1:
        BACKUP_SERVERS_GRPC = (int(os.getenv("GRPC_PORT2")), int(os.getenv("GRPC_PORT3")))
    elif SERVER_NUM == 2:
        BACKUP_SERVERS_GRPC = (int(os.getenv("GRPC_PORT1")), int(os.getenv("GRPC_PORT3")))
    elif SERVER_NUM == 3:
        BACKUP_SERVERS_GRPC = (int(os.getenv("GRPC_PORT1")), int(os.getenv("GRPC_PORT2")))
    

    # Set primary if specified
    if len(sys.argv) == 3:
        if sys.argv[2].upper() == "PRIMARY":
            is_primary = True

    # Run the Flask app
    FLASK_PORT = int(os.getenv(f"CENTRAL_SERVER{SERVER_NUM}_URL").split(':')[2])
    flask_thread = threading.Thread(target=app.run, kwargs={'debug': True, 'port': FLASK_PORT, 'use_reloader': False})
    flask_thread.start()

    # Run the gRPC servers
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=2))
    replication_pb2_grpc.add_SequenceServicer_to_server(SequenceService(), server)
    heartbeat_service_pb2_grpc.add_ViewServiceServicer_to_server(ViewService(), server)
    server.add_insecure_port(f'localhost:{GRPC_PORT}')
    print("Server starting...")
    server.start()
    start_heartbeat()

    server.wait_for_termination()
