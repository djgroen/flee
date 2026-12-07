from flee.SimulationSettings import SimulationSettings
import numpy as np
import sys
import os     
import pandas as pd
import glob

__demographics = {}


def get_attribute_ratio(location, attr_name):
    """
    Summary:
        Returns the ratio of the attribute value to the total attribute value
        for the demographic group that attr_name belongs to.

    Args:
        location (Location): Location object
        attr_name (str): Attribute value (e.g. "christian")

    Returns:
        float: Ratio of the attribute value to the total for its group.
    """

    # Prefer the group total when the demographic group is known. This works
    # for camps too, where pop == 0 (capacity is used to scale the baseline).
    for attribute, df in __demographics.items():
        values = df[attribute].tolist()
        if attr_name in values:
            total = sum(
                float(location.attributes.get(v, 0.0) or 0.0) for v in values
            )
            if total > 0:
                return float(location.attributes.get(attr_name, 0.0) or 0.0) / total
            return 0.0

    pop = location.pop
    if float(location.pop) < 1.0:
        pop = 100000000 #default to enormous pop to eliminate ethnicity bonus.

    if attr_name not in location.attributes:
        print(f"ERROR: Attribute name {attr_name} was missing for at least one location in the locations.csv file. Perhaps some of the CSV columns are misaligned or missing?", file=sys.stderr)
        sys.exit()

    return float(location.attributes[attr_name]) / pop


def _get_static_share(location_name, attribute, value):
    """
    Summary:
        Returns the static share of a demographic value for a location, based
        on the demographics_<attribute>.csv file. Falls back to Default.

    Args:
        location_name (str): Location name.
        attribute (str): Demographic attribute name (e.g. "religion").
        value (str): Demographic value (e.g. "christian").

    Returns:
        float: Share between 0 and 1.
    """
    df = __demographics.get(attribute)
    if df is None:
        return 0.0

    column = location_name if location_name in df.columns else "Default"
    weights = pd.to_numeric(df[column], errors="coerce").fillna(0.0)
    total = float(weights.sum())
    if total <= 0.0 and column != "Default":
        column = "Default"
        weights = pd.to_numeric(df[column], errors="coerce").fillna(0.0)
        total = float(weights.sum())
    if total <= 0.0:
        return 0.0

    rows = df[df[attribute] == value]
    if rows.empty:
        return 0.0
    weight = pd.to_numeric(rows.iloc[0][column], errors="coerce")
    if pd.isnull(weight):
        return 0.0
    return float(weight) / total


def _location_scale(location):
    """Scale used to turn a share into a population-like count."""
    pop = float(getattr(location, "pop", 0.0) or 0.0)
    if pop >= 1.0:
        return pop
    capacity = float(getattr(location, "capacity", 0.0) or 0.0)
    return capacity if capacity >= 1.0 else 1.0


def init_location_demographic_attributes(e):
    """
    Summary:
        Seeds each location's demographic attributes with static shares from
        the demographics files, scaled to the location's population/capacity.
    """
    for l in e.locations:
        scale = _location_scale(l)
        for attribute, values in e.demographics_list.items():
            for value in values:
                l.attributes[value] = (
                    _get_static_share(l.name, attribute, value) * scale
                )


def _read_demographic_csv(e, csvname):
  """
  Summary:
        Reads a CSV file containing demographic information for a location.
        The CSV file should be named "demographics_<attribute>.csv".
        The attribute name is extracted from the filename.
        The CSV file should be located in the input_csv directory.
        Attribute CSV files have the following format:
        Value,Default,LocA,LocB,...
        ValueA,weight for that value by Default, ...

  Args:
        e (Ecosystem): Ecosystem object
        csvname (str): Name of the CSV file to read.

  Returns:
        None.
  """
  global __demographics
  attribute = (csvname.split(os.sep)[-1].split('.')[0]).split('_')[1]

  if not os.path.exists(csvname):
      return

  df = pd.read_csv(csvname)

  #if SimulationSettings.log_levels["init"] > -1:
  print(csvname, file=sys.stderr)
  print("INFO: ", attribute, " attributes loaded, with columns:", df.columns, file=sys.stderr)

  __demographics[attribute] = df


def get_attribute_values(attribute):
    print("DEMO: ", __demographics, file=sys.stderr)
    print("DEMO-ATTR: ", __demographics[attribute], file=sys.stderr)
    print("DEMO-ATTR2: ", __demographics[attribute][attribute].to_list(), file=sys.stderr)
    return __demographics[attribute][attribute].to_list()


def init_demographics(e):
  """
  Summary:
      Reads all CSV files containing demographic information for a location.
      The CSV files should be named "demographics_<attribute>.csv".
      The attribute name is extracted from the filename.
      The CSV files should be located in the input_csv directory.
      Attribute CSV files have the following format:
      Value,Default,LocA,LocB,...R
      ValueA,weight for that value by Default, ...

  Args:
      e (Ecosystem): Ecosystem object

  Returns:
      None.
  """
  if not os.path.exists(f"{e.demographics_test_prefix}"):
      print(f"WARNING: could not find the directory where input demographic files could reside. Path given is: {e.demographics_test_prefix}", file=sys.stderr)
      return

  csv_list = glob.glob(os.path.join(e.demographics_test_prefix, "demographics_*.csv"))

  print(f"Reading demographics information from {csv_list}", file=sys.stderr)

  for csvname in csv_list:
      _read_demographic_csv(e, csvname)
      print(f"demographics file:{csvname}", file=sys.stderr)


def _draw_sample(e, loc, attribute):
  """
  Summary:
      Draw a sample from the attribute distribution for a location.
      If the attribute is not found, return -1.

  Args:
      e (Ecosystem): Ecosystem object
      loc (Location): Location object
      attribute (str): Attribute name

  Returns:
      float: Sample from the attribute distribution.
  """
  #print(__demographics[attribute], file=sys.stderr)
  #print(__demographics[attribute].iloc[0]['Default'], file=sys.stderr)
  if attribute in __demographics:
    if (loc.name in __demographics[attribute].columns
        and __demographics[attribute][loc.name].sum() > 0):
      a = __demographics[attribute].sample(n=1,weights=loc.name)
    else:
      a = __demographics[attribute].sample(n=1,weights='Default')
  else:
    return -1

  return a.iloc[0][attribute]


def draw_samples(e,loc):
    """
    Summary:
        Draw samples from all optional attributes.

    Args:
        e (Ecosystem): Ecosystem object
        loc (Location): Location object

    Returns:
        Dict: Dictionary of attribute names and values.
    """
    samples = {}
    for a in __demographics.keys():
        samples[a] = _draw_sample(e, loc, a)
    return samples


def update_locations_demographic_attributes(e, parallel_mode=False):
    #Gather and sum all scores and copy them to location attribute values

    if parallel_mode:
        scores = type(e).scores
        base_offset = e.scores_per_location - sum(
            len(values) for values in e.demographics_list.values()
        )
        for l in e.locations:
            scale = _location_scale(l)
            i = base_offset
            for attr_name in e.demographics_list:
                for v in e.demographics_list[attr_name]:
                    l.attributes[v] = (
                        _get_static_share(l.name, attr_name, v) * scale
                        + scores[l.id * e.scores_per_location + i]
                    )
                    i += 1

    else:
        return


def update_demographic_attributes(e, parallel_mode=False):

    # Reset the values of all the demographic attributes to the static
    # baseline (or 0 if no static demographic file is available).
    for l in e.locations:
        scale = _location_scale(l)
        for attr_name in e.demographics_list:
            for v in e.demographics_list[attr_name]:
                l.attributes[v] = _get_static_share(l.name, attr_name, v) * scale

    # Collect all the attributes
    if parallel_mode:
        scores = type(e).scores
        base_offset = e.scores_per_location - sum(
            len(values) for values in e.demographics_list.values()
        )
        num_demographic_values = e.scores_per_location - base_offset
        for l in e.locations:
            for i in range(num_demographic_values):
                scores[l.id * e.scores_per_location + base_offset + i] = 0

        for a in e.agents:
            attribute_offset = 0
            for attribute_name in e.demographics_list.keys():
                agent_attribute_value = a.attributes[attribute_name]
                val_index = 0
                for v in e.demographics_list[attribute_name]:
                    if agent_attribute_value == v:
                        break
                    val_index += 1
                scores[
                    a.location.id * e.scores_per_location
                    + base_offset
                    + attribute_offset
                    + val_index
                ] += 1
                attribute_offset += len(e.demographics_list[attribute_name])
        
    else:
        for a in e.agents:
            for attribute_name in e.demographics_list.keys():
                agent_attribute_value = a.attributes[attribute_name]
                a.location.attributes[agent_attribute_value] += 1
