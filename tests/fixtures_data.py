"""测试共用的样例数据：合法题目、非法题目。"""

VALID_CHOICE = {
    "knowledge_point_id": "loop",
    "type": "single_choice",
    "difficulty": 2,
    "stem": "下面程序执行后 s 的值是多少？",
    "options": [
        {"key": "A", "text": "15"},
        {"key": "B", "text": "10"},
        {"key": "C", "text": "14"},
        {"key": "D", "text": "5"},
    ],
    "answer": "A",
    "explanation": "循环把 1~5 累加，结果是 15；10 是漏加 5 的典型错误。",
    "test_cases": [],
}

VALID_CODE = {
    "knowledge_point_id": "loop",
    "type": "code",
    "difficulty": 3,
    "stem": "输入一个整数 n，输出 1 到 n 的和。",
    "answer": (
        "#include <stdio.h>\n"
        "int main(void){int n,i,s=0;if(scanf(\"%d\",&n)!=1)return 1;"
        "for(i=1;i<=n;i++)s+=i;printf(\"%d\\n\",s);return 0;}\n"
    ),
    "explanation": "用循环累加 1 到 n；注意 n 从 1 开始。",
    "test_cases": [
        {"stdin": "5\n", "expected_stdout": "15\n"},
        {"stdin": "1\n", "expected_stdout": "1\n"},
    ],
}

VALID_FILL = {
    "knowledge_point_id": "operator",
    "type": "fill_blank",
    "difficulty": 1,
    "stem": "在 C 语言中，让变量 i 先自增再参与运算的写法是？",
    "answer": "i++|++i",
    "explanation": "自增可以用 i++ 或 ++i 表达，区别在取值时机。",
    "test_cases": [],
}
