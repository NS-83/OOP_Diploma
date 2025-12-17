import json
import sys
from time import sleep
import requests
import random
from tqdm import tqdm

MAX_ATTEMPTS = 30 #Максимальное количество проверок статуса операции загрузки файла


class MakeRequest:
    """
        Выполняет HTTP-запрос с обработкой ошибок.
        В случае ощибки выполнения запроса программа останавливается.

        Args:
            method (str): HTTP-метод запроса
            url (str): URL для запроса
            params (dict, optional): Параметры запроса
            headers (dict, optional): Заголовки запроса

        Returns:
            dict: Ответ от сервера в формате JSON

        Raises:
            SystemExit: При возникновении ошибки запроса
        """

    @staticmethod
    def _make_request(method, url, params=None, headers=None):
        try:
            response = requests.request(method, url, params=params, headers=headers)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f'Ошибка {e}')
            sys.exit()


class DogsApi(MakeRequest):
    """
    Класс для работы с Dog API

    Содержит методы для получения изображений собак по породам.

    Attributes:
        breed (str): Название породы собаки
        _base_url (str): Базовый URL Dog CEO API
    """
    def __init__(self, breed):
        self.breed = breed
        self._base_url = 'https://dog.ceo/api/breed/'

    def get_breed_pictures(self):
        """
         Получает все изображения для указанной породы и ее подпород.

         Returns:
             dict: Словарь, где ключи - названия пород/подпород,
                   значения - словари {имя_файла: URL_изображения}
         """
        sub_breeds = self._get_sub_breeds()['message']
        url = f'{self._base_url}{self.breed}/images'
        result = self._make_request('get', url)['message']
        breeds_dict = {}
        if sub_breeds:
            for sub_breed in sub_breeds:
                breeds_dict[f'{sub_breed.capitalize()} {self.breed}'] \
                    = list(filter(lambda x: sub_breed in x, result))
        else:
            breeds_dict[self.breed.capitalize()] = result
        return {k: self._generate_file_names(v, sub_breeds) for k, v in breeds_dict.items()}

    def _get_sub_breeds(self):
        """
                Получает список подпород для текущей породы.

                Returns:
                    dict: Ответ API со списком подпород

        """
        url = f'{self._base_url}{self.breed}/list'
        result = self._make_request('get', url)
        return result

    def _generate_file_names(self, pictures_urls, sub_breeds):
        """
               Генерирует имена файлов на основе URL изображений.

               Args:
                   pictures_urls (list): Список URL изображений
                   sub_breeds (list): Список подпород (может быть пустым)

               Returns:
                   dict: Словарь {имя_файла: URL_изображения}
               """
        files_data = {}
        for picture_url in pictures_urls:
            url_parts = picture_url.split('/')
            if sub_breeds:
                # Для подпород: формат имени "подпорода_основнаяпорода_имяфайла"
                sub_breed_parts = url_parts[-2].split('-')
                files_data[f'{sub_breed_parts[1]}_{sub_breed_parts[0]}_{url_parts[-1]}'] = picture_url
            else:
                # Для основных пород: формат имени "порода_имяфайла"
                files_data[f'{self.breed.capitalize()}_{url_parts[-1]}'] = picture_url
        return files_data


class YandexApi(MakeRequest):
    """
       Класс для работы с Яндекс.Диск API.

       Предоставляет методы для загрузки изображений на Яндекс.Диск.

       Attributes:
           headers (dict): Заголовки для запросов к API Яндекс.Диска
           _files_info (list): Список информационных сообщений о загрузке файлов
           _base_url (str): Базовый URL API Яндекс.Диска
       """
    def __init__(self, token):
        self.headers = {
            'Authorization': f'OAuth {token}',
            'Content-Type': 'application/json'
        }
        self._files_info = []
        self._base_url = 'https://cloud-api.yandex.net/v1/disk/resources'

    def upload_pictures(self, pictures_dict):
        """
        Загружает изображения на Яндекс.Диск в соответствующие папки пород.

        Для каждой породы создается папка, выбирается случайное незагруженное
        изображение и загружается на диск.

        Args:
            pictures_dict (dict): Словарь с данными для загрузки,
             формат: {порода: {имя_файла: URL}}
        """
        def add_upload_result_data(success, breed_name, file_name):
            """
            Добавляет сообщение о результате загрузки в историю.

            Args:
                success (bool): Успешность операции загрузки
                breed_name (str): Название породы
                file_name (str): Имя файла
            """
            message = f'Для породы {breed_name} загружен файл {file_name}' if success \
                else f'Не удалось загрузить файл {file_name} для породы {breed_name}'
            self._files_info.append(message)

        # Получаем список существующих папок на диске
        existing_folders = self._get_existing_folders()
        for breed, breed_files in tqdm(pictures_dict.items()):
            existing_files = set()
            if breed in existing_folders:
                # Получаем список уже загруженных файлов в этой папке
                existing_files = self._get_files_in_folder(breed)
            else:
                self._create_folder(breed)
            # Определяем, какие файлы еще не загружены
            breed_files_names = {k for k in breed_files.keys()}
            available_files_names = breed_files_names - existing_files
            if available_files_names:
                file_to_upload = random.choice(list(available_files_names))
                file_url = breed_files.get(file_to_upload)
                path = f'{breed}/{file_to_upload}'
                params = {'path': path, 'url': file_url}
                operation_result = self._upload_picture(params)
                if operation_result and 'href' in operation_result.keys():
                    time_out = True
                    operation_url = operation_result['href']
                    for i in range(MAX_ATTEMPTS):
                        sleep(1)
                        operation_status_query = self._make_request('get', operation_url, headers=self.headers)
                        operation_status = operation_status_query['status']
                        if operation_status == 'success':
                            add_upload_result_data(True, breed, file_to_upload)
                            time_out = False
                            break
                        elif operation_status == 'failed':
                            add_upload_result_data(False, breed, file_to_upload)
                            time_out = False
                            break
                    if time_out:
                        add_upload_result_data(False, breed, file_to_upload)
                else:
                    add_upload_result_data(False, breed, file_to_upload)
            else:
                self._files_info.append(f'Для породы {breed} загружены все возможные файлы')
            self._save_result()

    def _create_folder(self, folder):
        """
        Создает папку на Яндекс.Диске.

        Args:
            folder (str): Название создаваемой папки
        """
        url = self._base_url
        params = {'path': folder}
        self._make_request('put', url, params, self.headers)

    def _get_existing_folders(self):
        """
        Получает список всех папок в корневом каталоге Яндекс.Диска.

        Returns:
            list: Список названий папок
                """
        url = self._base_url
        params = {'path': '/'}
        result = self._make_request('get', url, params, self.headers)
        items = result['_embedded']['items']
        folders_list = [item['name'] for item in items if item['type'] == 'dir']
        return folders_list

    def _get_files_in_folder(self, folder):
        """
        Получает список файлов в указанной папке.

        Args:
           folder (str): Название папки

        Returns:
              set: Множество имен файлов в папке
        """
        url = self._base_url
        params = {'path': f'/{folder}'}
        result = self._make_request('get', url, params, self.headers)
        items = result['_embedded']['items']
        files_list = {item['name'] for item in items if item['type'] == 'file'}
        return files_list

    def _upload_picture(self, params):
        """
        Инициирует загрузку файла на Яндекс.Диск по URL.

        Args:
            params (dict): Параметры запроса:
                - path: Путь для сохранения файла на диске
                - url: URL исходного файла

        Returns:
            dict or None: Ответ API с информацией об операции или None при ошибке
        """
        url = f'{self._base_url}/upload'
        return self._make_request('post', url, params, self.headers)

    def _save_result(self):
        """
        Сохраняет историю операций в JSON-файл.

        Файл сохраняется как 'result.json' в текущей директории.
        """
        with open('result.json', 'w', encoding='utf-8') as f:
            json.dump(self._files_info, f, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    users_breed = input('Введите породу собаки: ')
    api_token = input('Введите токен Яндекс диска: ')
    dogs_api = DogsApi(users_breed)
    disk_api = YandexApi(api_token)
    dogs_pictures = dogs_api.get_breed_pictures()
    disk_api.upload_pictures(dogs_pictures)
