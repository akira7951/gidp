from abc import ABC, abstractmethod

class SDKDataServicesInterface(ABC):
    @abstractmethod
    def _invoke_data_service(self, sdk_input_request):
        pass

