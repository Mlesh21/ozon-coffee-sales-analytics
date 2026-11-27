import numpy as np
import pandas as pd

df = pd.read_excel('OZON_тестовое excel.xlsx')

print('Размер таблицы:', df.shape)
print('Полных дубликатов строк:', df.duplicated().sum())
print('Уникальных номеров заказов:', df['Номер заказа'].nunique())
print('Уникальных номеров отправлений:', df['Номер отправления'].nunique())

dup_shipments = df[df.duplicated(subset=['Номер отправления'], keep=False)]
print('Строк с одинаковым номером отправления:', len(dup_shipments))
if len(dup_shipments) > 0:
  print(
      dup_shipments[[
          'Номер заказа',
          'Номер отправления',
          'Артикул',
          'Количество',
          'Ваша цена',
          'Сумма отправления',
      ]].head(6)
  )

df['Принят в обработку'] = pd.to_datetime(df['Принят в обработку'], format='%d.%m.%Y %H:%M')
df['Дата доставки'] = pd.to_datetime(df['Дата доставки'], format='%d.%m.%Y %H:%M')

df['Дата заказа'] = df['Принят в обработку'].dt.date
df['Месяц'] = df['Принят в обработку'].dt.month

df['Срок доставки, дней'] = ((df['Дата доставки'] - df['Принят в обработку']).dt.total_seconds()/ 3600/ 24).round(1)

print('\nПроверка новых столбцов с датами:')
print(
    df[[
        'Принят в обработку',
        'Дата доставки',
        'Дата заказа',
        'Месяц',
        'Срок доставки, дней',
    ]].head()
)
df['Фасовка, г'] = df['Артикул'].str.split('-').str[-1].astype(int)
cogs_dict = {1000: 700, 800: 600, 500: 450, 250: 250}
df['Себестоимость ед., руб'] = df['Фасовка, г'].map(cogs_dict)
df['Общий вес, кг'] = df['Фасовка, г'] * df['Количество'] / 1000
df['Себестоимость итого, руб'] = df['Себестоимость ед., руб'] * df['Количество']
df['Тип помола'] = np.where(
    df['Артикул'].str.contains('-MOL-'), 'Молотый', 'Зерно'
)
def get_product_line(name):
  text = str(name).lower()

  if 'без кофеина' in text:
    return 'Декаф'
  elif 'ароматизированный' in text:
    return 'Ароматизированный'
  elif '/' in text:
    return 'Купаж'
  elif '100% робуста' in text:
    return '100% Робуста'
  else:
    return '100% Арабика'

df['Линейка продукта'] = df['Название товара'].apply(get_product_line)
print('Пропусков в себестоимости:', df['Себестоимость ед., руб'].isna().sum())
print('\nСводка по линейкам и помолу (количество строк в выгрузке):')
print(
    df.groupby(['Линейка продукта', 'Тип помола', 'Фасовка, г'])[
        'Номер отправления'
    ].count().reset_index(name='Количество')
)
is_delivered = df['Статус'] == 'Доставлен'
df['Выручка, руб'] = np.where(is_delivered, df['Сумма отправления'], 0)
df['Себестоимость итого, руб'] = np.where(
    is_delivered, df['Себестоимость ед., руб'] * df['Количество'], 0
)
df['Расходы Ozon (45%), руб'] = df['Выручка, руб'] * 0.45
df['Прибыль, руб'] = df['Выручка, руб'] * 0.55 - df['Себестоимость итого, руб']
df['Убыточный заказ'] = np.where(
    is_delivered & (df['Прибыль, руб'] < 0), 'В убыток', 'В плюс'
)

print('Выручка:', round(df['Выручка, руб'].sum()))
print('Себестоимость:', round(df['Себестоимость итого, руб'].sum()))
print('Прибыль:', round(df['Прибыль, руб'].sum()))
print(
    'Рентабельность, %:',
    round(df['Прибыль, руб'].sum() / df['Выручка, руб'].sum() * 100, 1),
)

df['Тип логистики'] = np.where(
    df['Кластер отгрузки'] == df['Кластер доставки'],
    'Локальная',
    'Кросс-кластер',
)
df['Маршрут доставки'] = (
    df['Кластер отгрузки'].fillna('Не указан')
    + ' -> '
    + df['Кластер доставки'].fillna('Не указан')
)

df['Бустинг'] = np.where(
    df['Акции'].str.contains('бустинг', case=False, na=False),
    'С бустингом',
    'Без бустинга',
)

promo_counts = df['Акции'].dropna().str.split(', ').explode().value_counts()
rare_promos = set(promo_counts[promo_counts < 20].index)

def get_promo_type(promo_str):
  text = str(promo_str)
  if any(p in rare_promos for p in text.split(', ')):
    return 'Индивидуальные промо (раздачи / свои)'
  elif 'высокая цена' in text or '+100 р' in text or 'сток' in text:
    return 'Региональная наценка селлера'
  else:
    return 'Базовые акции Ozon'

df['Тип акции'] = df['Акции'].apply(get_promo_type)

print('\nДоля локальной и кросс-кластерной логистики (по доставленным), %:')
print(
    (df[is_delivered]['Тип логистики'].value_counts(normalize=True) * 100).round(1)
)

print('\nСводка по типам акций (доставленные заказы):')
print(
    df[is_delivered]
    .groupby('Тип акции')
    .agg(
        Заказов=('Количество', 'sum'),
        Средняя_цена=('Ваша цена', 'mean'),
        Сумма_прибыли=('Прибыль, руб', 'sum'),
    )
    .round(0)
)

sku_table = (
    df[is_delivered]
    .groupby(
        ['Артикул', 'Линейка продукта', 'Фасовка, г', 'Тип помола'],
        as_index=False,
    )
    .agg(
        Продажи_шт=('Количество', 'sum'),
        Тоннаж_кг=('Общий вес, кг', 'sum'),
        Выручка_руб=('Выручка, руб', 'sum'),
        Себестоимость_руб=('Себестоимость итого, руб', 'sum'),
        Прибыль_руб=('Прибыль, руб', 'sum'),
        Средняя_цена=('Ваша цена', 'mean'),
        Мин_цена=('Ваша цена', 'min'),
    )
)


sku_table['Маржинальность, %'] = (
    sku_table['Прибыль_руб'] / sku_table['Выручка_руб'] * 100
).round(1)
sku_table['Прибыль на 1 шт, руб'] = (
    sku_table['Прибыль_руб'] / sku_table['Продажи_шт']
).round(0)
sku_table['Прибыль на 1 кг зерна, руб'] = (
    sku_table['Прибыль_руб'] / sku_table['Тоннаж_кг']
).round(0)

sku_table = sku_table.sort_values(by='Прибыль_руб', ascending=False).reset_index(
    drop=True
)
sku_table['Доля прибыли, %'] = (
    sku_table['Прибыль_руб'] / sku_table['Прибыль_руб'].sum() * 100
).round(2)
sku_table['Накопительная доля, %'] = sku_table['Доля прибыли, %'].cumsum()

sku_table['ABC_прибыль'] = np.where(
    sku_table['Накопительная доля, %'] <= 80,
    'A',
    np.where(sku_table['Накопительная доля, %'] <= 95, 'B', 'C'),
)

df['ABC_прибыль'] = df['Артикул'].map(
    sku_table.set_index('Артикул')['ABC_прибыль']
)
print('\nРаспределение товаров по группам ABC:')
print(
    sku_table.groupby('ABC_прибыль').agg(
        Кол_во_SKU=('Артикул', 'count'),
        Сумма_прибыли=('Прибыль_руб', 'sum'),
        Доля_прибыли=('Доля прибыли, %', 'sum'),
    )
)

print('\nТоп-15 товаров по прибыли (ABC-таблица):')
print(
    sku_table[[
        'Артикул',
        'Продажи_шт',
        'Прибыль_руб',
        'Маржинальность, %',
        'Прибыль на 1 кг зерна, руб',
        'Доля прибыли, %',
        'Накопительная доля, %',
        'ABC_прибыль',
    ]]
    .head(15)
    .to_string()
)

# Выгрузка данных
df.to_csv('ozon_bi_data.csv', index=False, sep=';', encoding='utf-8-sig', decimal=',')
sku_table.to_excel('ozon_sku_abc.xlsx', index=False)