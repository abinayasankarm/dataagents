import torch.nn as nn
import torch.nn.functional as F
from torch_geometric.nn import GCNConv

#from torch_geometric.data import Data
#x = torch.tensor([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0], [7.0, 8.0]], dtype=torch.float)
#edge_index = torch.tensor([[0, 1, 1, 2],[1, 0, 2, 3]], dtype=torch.long)
#y  = torch.tensor([0,1,0,1], dtype=torch.long)
#graph_data = Data(x=x, edge_index=edge_index, y=y)
#print(graph_data)

class SimpleGNN(nn.Module):
    def __init__(self, num_features, num_classes):
        super(SimpleGNN, self).__init__()
        # First GCN Layer: Reduces input features to a hidden dimension (e.g., 16)
        self.conv1 = GCNConv(num_features, 16)
        # Second GCN Layer: Outputs to the final number of classes
        self.conv2 = GCNConv(16, num_classes)

    def forward(self, data):
        x, edge_index = data.x, data.edge_index
        
        # First convolution followed by a ReLU activation function
        x = self.conv1(x, edge_index)
        x = F.relu(x)
        x = F.dropout(x, p=0.5, training=self.training) # Regularization
        
        # Second convolution to yield raw class scores (logits)
        x = self.conv2(x, edge_index)
        
        return x

# Instantiate model: 2 input features, 2 output target classes
model = SimpleGNN(num_features=2, num_classes=2)
print(model)

