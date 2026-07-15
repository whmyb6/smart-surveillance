import requests
url ="https://api.themoviedb.org/3/search/movie?query=the%20matrix&include_adult=false&language=en-Us&page=1"
headers={
	"accept":"application/json" ,
	#"Authorization":"Bearer eyJhbGciOiJIUzl1NiJ9.eyJhdWQiOil5ZTA3ZDI0ZWVIZmRIMWUyOWY4YzQ1MzA3ZDVIM2RjYylslm5iZil6MTcyNjQ3MTUwMi40NTIsInN1Yil6ljY2ZTdkZDRIMDUwZjE0ZTRmY2NmZGJmMilslnNjb3BIcyl6WyJhcGlfcmVhZCJdLCJ2ZXJzaW9uljoxfQ.XJhZpUfojsJ1FFiZsFwkvu4UjUwUwQeqspzlFTOFe68"
	"Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJhdWQiOiIzMDczM2U0MjJlYTI5ZGI0MGIzNjgzNWE1NjU1M2RhZiIsIm5iZiI6MTc0NDM1MjE2MS40NTEsInN1YiI6IjY3ZjhiM2ExN2Y3MGFjMWEyMWQ5MjQ0NiIsInNjb3BlcyI6WyJhcGlfcmVhZCJdLCJ2ZXJzaW9uIjoxfQ.DfX7E6-dq2mXNrUiWAxV72ts-YXe_53s-bL7aXtPuWg"
}

response = requests.get(url, headers=headers)
print(response.text)


# Python改写代码


import json

# 定义API的URL和查询参数
url = 'https://api.themoviedb.org/3/search/movie'
params = {
    'query': 'Jack+Reacher'
}

# 定义请求头，包括Authorization
headers = {
	"accept":"application/json" ,
    'Authorization': 'Bearer eyJhbGciOiJIUzI1NiJ9.eyJhdWQiOiIzMDczM2U0MjJlYTI5ZGI0MGIzNjgzNWE1NjU1M2RhZiIsIm5iZiI6MTc0NDM1MjE2MS40NTEsInN1YiI6IjY3ZjhiM2AxN2Y3MGFjMWEyMWQ5MjQ0NiIsInNjb3BlcyI6WyJhcGlfcmVhZCJdLCJ2ZXJzaW9uIjoxfQ.DfX7E6-dq2mXNrUiWAxV72ts-YXe_53s-bL7aXtPuWg'
}

# 发送GET请求
response = requests.get(url, params=params, headers=headers)

# 检查请求是否成功
if response.status_code == 200:
    # 解析并打印JSON响应
    data = response.json()
    print(json.dumps(data, indent=4))
else:
    # 打印错误信息
    print(f"请求失败，状态码：{response.status_code}，内容：{response.text}")


import requests

url = "https://api.themoviedb.org/3/discover/movie?include_adult=false&include_video=false&language=en-US&page=1&sort_by=popularity.desc"

headers = {
    "accept": "application/json",
    "Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJhdWQiOiIzMDczM2U0MjJlYTI5ZGI0MGIzNjgzNWE1NjU1M2RhZiIsIm5iZiI6MTc0NDM1MjE2MS40NTEsInN1YiI6IjY3ZjhiM2ExN2Y3MGFjMWEyMWQ5MjQ0NiIsInNjb3BlcyI6WyJhcGlfcmVhZCJdLCJ2ZXJzaW9uIjoxfQ.DfX7E6-dq2mXNrUiWAxV72ts-YXe_53s-bL7aXtPuWg"
}

response = requests.get(url, headers=headers)

print(response.text)


import requests

url = "https://api.themoviedb.org/3/discover/movie?include_adult=false&include_video=false&language=zh-CN&page=6&primary_release_year=2025&sort_by=popularity.desc"

headers = {
    "accept": "application/json",
    "Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJhdWQiOiIzMDczM2U0MjJlYTI5ZGI0MGIzNjgzNWE1NjU1M2RhZiIsIm5iZiI6MTc0NDM1MjE2MS40NTEsInN1YiI6IjY3ZjhiM2ExN2Y3MGFjMWEyMWQ5MjQ0NiIsInNjb3BlcyI6WyJhcGlfcmVhZCJdLCJ2ZXJzaW9uIjoxfQ.DfX7E6-dq2mXNrUiWAxV72ts-YXe_53s-bL7aXtPuWg"
}

response = requests.get(url, headers=headers)

print(response.text)