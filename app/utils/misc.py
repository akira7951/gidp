def company_status(cs: int)->str:
    match cs:
        case 1|2|4|14|20:
            status = '上市'
        case 5|6|13|19:
            status = '下市'
        case 8|14|16:
            status = '未上市'
        case _:
            status = 'Unknown'
    return status
