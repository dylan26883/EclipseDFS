import node
from filesplit.split import Split
from filesplit.merge import Merge
import os
import hashlib
import dotenv

dotenv.load_dotenv()

def get_whole_filename(fname:str)->str:
	l=fname.split("_")
	return "_".join(l[:-1])+"."+l[-1].split(".")[1]

class Split_Util:
	def __init__(self, knode:node.Node):
		self.knode=knode

	def hash_file(self,fname:str)->str:
		file_id_hash=hashlib.new("sha256")
		file_id_hash.update(os.getenv('USER_UUID').encode())
		file_id_hash.update(fname.encode())
		with(open(fname, "rb") as file):
			while True:
				chunk=file.read(2048)  # Read file in chunks
				if not chunk:
					break
				file_id_hash.update(chunk)
		return file_id_hash.hexdigest()

	def hash_parts(self,fname:str,fsize:int):
		fname = fname[2:] if fname[0:2]=="./" else fname
		filehash = self.hash_file(fname)
		partsfile = open(get_whole_filename(fname)+".parts","a")
		partsfile.write(fname + "," + filehash + "\n")
		partsfile.close()

	async def send_file_part(self, fname:str,filehash):
		with open(fname,"rb") as file:
			await self.knode.store_file_chunk(filehash,file.read())
		os.remove(fname)

	async def retrieve_file_parts(self,fname):
		with open(fname+".parts","r") as file:
			line=file.readline()
			while line:
				part_data=line.split(",")
				with open(part_data[0],"wb") as chunk_file:
					chunk=await self.knode.retrieve_file_chunk(part_data[1].strip("\n"))
					chunk_file.write(chunk)
				line=file.readline()

	async def file_split(self,fname:str):
		# link=False
		# #split = Split(fname,"." if fname.rfind("/")==-1 else "/".join(fname.split("/")[:-1]))
		# if fname.rfind("/")!=-1:
		# 	os.symlink(fname,fname.split("/")[-1])
		# 	link=True
		# 	fname=fname.split("/")[-1]
		link = False
		original_fname = fname
		# Check if the file is specified with a relative path starting with './'
		# and normalize it by removing the './' prefix
		if fname.startswith('./'):
			fname = fname[2:]

    	# Check if a symlink or file with the desired name already exists
		target_fname = os.path.basename(fname)
		if os.path.exists(target_fname):
			os.remove(target_fname)  # Remove if it exists

		# Create a symlink to the original file if it's in a different directory
		if os.path.dirname(original_fname):
			os.symlink(original_fname, target_fname)
			link = True
			fname = target_fname

		split = Split(fname,".")
		split.manfilename=fname+".manifest"
		try:
			os.remove(fname+".parts") #send_file_part uses append, so we need a fresh .parts file
		except OSError:
			pass
		split.bysize(4096,callback=self.hash_parts)
		try:
			file = open(fname + ".parts", "r")
			line = file.readline()
			while line:
				part_data = line.split(",")
				await self.send_file_part(part_data[0],part_data[1].strip("\n"))
				line = file.readline()
			file.close()

			#now send the .parts file onto the network
			parts_hash=self.hash_file(fname+".parts")
			with open("files.iftp","a") as files_list:
				files_list.write(fname+","+parts_hash+"\n")
				await self.send_file_part(fname+".parts",parts_hash)

			os.remove("uploaded_files/"+fname)
			if link:
				os.remove(fname)
			print(fname+" successfully sent.")
		except IOError as e: #--TODO: Change this from a try-except block?--
			print(e)
			print(fname+" could not send correctly.")

	async def file_join(self,fname:str):
		#get .parts file from the network
		parts_hash=""
		with open("files.iftp","r") as files_list:
			flist=files_list.readlines()
			for f in flist:
				line=f.split(",")
				if line[0]==fname:
					parts_hash=line[1].strip("\n")
					break
		with open(fname+".parts","wb") as file:
			print(parts_hash)
			chunk=await self.knode.retrieve_file_chunk(parts_hash.strip("\n"))
			file.write(chunk)

		if not os.path.exists(fname+".manifest"):
			raise Exception(fname+".manifest not found.")
		await self.retrieve_file_parts(fname)
		merge = Merge(".", "merged_files", fname)
		merge.manfilename=fname+".manifest"
		merge.merge(cleanup=False)
		#Do my own cleanup that keeps the manifest file around
		with open(fname+".parts","r") as file:
			line=file.readline()
			while line:
				os.remove(line.split(",")[0])
				line=file.readline()
		os.remove(fname+".parts")
		print(fname+" successfully retrieved.")